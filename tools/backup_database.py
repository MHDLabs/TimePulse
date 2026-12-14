"""Create a consistent, permission-restricted SQLite backup."""

from __future__ import annotations

import argparse
import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        type=Path,
        default=Path(os.getenv("DATABASE_PATH", "data/timepulse.sqlite3")),
    )
    parser.add_argument("--destination", type=Path, default=Path("backups"))
    parser.add_argument("--keep", type=int, default=7)
    return parser.parse_args()


async def create_backup(source_path: Path, destination_dir: Path, keep: int) -> Path:
    if keep < 1:
        raise ValueError("--keep must be at least 1")
    if not source_path.is_file():
        raise FileNotFoundError(f"Database file does not exist: {source_path}")

    destination_existed = destination_dir.exists()
    destination_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not destination_existed:
        try:
            destination_dir.chmod(0o700)
        except OSError:
            pass
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    destination = destination_dir / f"timepulse-{timestamp}.sqlite3"

    async with aiosqlite.connect(source_path) as source:
        async with aiosqlite.connect(destination) as target:
            await source.backup(target)

    try:
        destination.chmod(0o600)
    except OSError:
        pass

    backups = sorted(
        destination_dir.glob("timepulse-*.sqlite3"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    for old_backup in backups[keep:]:
        old_backup.unlink(missing_ok=True)
    return destination


async def main() -> None:
    args = parse_args()
    destination = await create_backup(args.database, args.destination, args.keep)
    print(f"Created backup: {destination}")
    print("The backup contains encrypted account sessions and must be protected.")


if __name__ == "__main__":
    asyncio.run(main())
