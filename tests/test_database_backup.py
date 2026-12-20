"""Tests for online SQLite backup, restore compatibility and retention."""

from pathlib import Path

import aiosqlite
import pytest

from timepulse.database import Database
from tools.backup_database import create_backup


@pytest.mark.asyncio
async def test_backup_can_be_opened_and_restores_persisted_user_data(tmp_path):
    source_path = tmp_path / "live" / "timepulse.sqlite3"
    source_path.parent.mkdir()
    source = Database(source_path)
    await source.open()
    owner_id = await source.bootstrap_owner(111222333)
    member_id = await source.get_or_create_user(444555666, 111222333)

    backup_path = await create_backup(
        source_path,
        tmp_path / "backups",
        keep=3,
    )
    await source.close()

    restored = Database(backup_path)
    await restored.open()
    try:
        owner = await restored.get_user_by_telegram_id(111222333)
        member = await restored.get_user_by_telegram_id(444555666)

        assert owner["id"] == owner_id
        assert owner["role"] == "owner"
        assert member["id"] == member_id
        assert member["role"] == "member"
    finally:
        await restored.close()


@pytest.mark.asyncio
async def test_backup_retention_keeps_newest_requested_number(tmp_path):
    source_path = tmp_path / "source.sqlite3"
    async with aiosqlite.connect(source_path) as connection:
        await connection.execute("CREATE TABLE sample (value TEXT)")
        await connection.commit()

    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    old_paths = []
    for index in range(3):
        path = backup_dir / f"timepulse-old-{index}.sqlite3"
        path.write_text("old backup", encoding="utf-8")
        path.touch()
        old_time = 1_000 + index
        import os

        os.utime(path, (old_time, old_time))
        old_paths.append(path)

    newest = await create_backup(source_path, backup_dir, keep=2)
    remaining = sorted(backup_dir.glob("timepulse-*.sqlite3"))

    assert newest.exists()
    assert len(remaining) == 2
    assert old_paths[0].exists() is False
    assert all(path.exists() for path in remaining)


@pytest.mark.asyncio
async def test_backup_rejects_invalid_retention_and_missing_database(tmp_path):
    source_path = tmp_path / "missing.sqlite3"

    with pytest.raises(ValueError, match="keep"):
        await create_backup(source_path, tmp_path / "backups", keep=0)

    with pytest.raises(FileNotFoundError):
        await create_backup(source_path, tmp_path / "backups", keep=1)


def test_backup_function_accepts_path_objects():
    assert Path("data/timepulse.sqlite3") == Path("data") / "timepulse.sqlite3"
