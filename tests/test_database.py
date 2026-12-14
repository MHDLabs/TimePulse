import aiosqlite
import pytest

from timepulse.database import Database, DatabaseError


@pytest.fixture
async def database(tmp_path):
    db = Database(tmp_path / "timepulse.sqlite3")
    await db.open()
    yield db
    await db.close()


@pytest.mark.asyncio
async def test_bootstrap_creates_one_owner(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    assert owner_id > 0
    owner = await database.get_user_by_telegram_id(111222333)
    assert owner["role"] == "owner"
    assert await database.bootstrap_owner(111222333) == owner_id


@pytest.mark.asyncio
async def test_bootstrap_refuses_silent_owner_replacement(database) -> None:
    await database.bootstrap_owner(111222333)
    with pytest.raises(DatabaseError):
        await database.bootstrap_owner(999888777)


@pytest.mark.asyncio
async def test_owner_scoped_service_and_composite_foreign_key(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    account_id = await database.create_pending_account(owner_id)
    challenge_id, _ = await database.create_challenge(owner_id, account_id, "token-hash", 300)
    await database.store_auth_recovery_session(
        owner_id, account_id, 111222333, "ciphertext", "test-key"
    )
    await database.complete_authentication(
        owner_id, account_id, challenge_id, 111222333, "ciphertext", "test-key"
    )
    state = await database.get_service_state(owner_id)
    assert state is not None
    assert state["enabled"] == 0

    async with database.transaction() as conn:
        with pytest.raises(aiosqlite.IntegrityError):
            await conn.execute(
                "INSERT INTO service_instances "
                "(id,user_id,account_id,service_key,enabled,status,config_json,created_at,updated_at) "
                "VALUES ('bad', 999999, ?, 'last_name_clock', 0, 'stopped', '{}', 'now', 'now')",
                (account_id,),
            )


@pytest.mark.asyncio
async def test_challenge_link_can_only_be_redeemed_once(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    account_id = await database.create_pending_account(owner_id)
    challenge_id, _ = await database.create_challenge(owner_id, account_id, "link-hash", 300)
    first = await database.redeem_challenge("link-hash", "browser-hash-one")
    second = await database.redeem_challenge("link-hash", "browser-hash-two")
    assert first and first["id"] == challenge_id
    assert second is None
    assert (await database.get_challenge_by_browser_hash("browser-hash-one"))["id"] == challenge_id


@pytest.mark.asyncio
async def test_authenticated_but_unverified_session_survives_restart_for_revocation(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    account_id = await database.create_pending_account(owner_id)
    challenge_id, _ = await database.create_challenge(owner_id, account_id, "recovery-token", 300)

    await database.store_auth_recovery_session(
        owner_id, account_id, 111222333, "encrypted-recovery-envelope", "test-key"
    )
    account = await database.get_account(owner_id)
    assert account["status"] == "revocation_pending"
    assert account["session_ciphertext"] == "encrypted-recovery-envelope"

    await database.cleanup_interrupted_auth()
    account = await database.get_account(owner_id)
    assert account["status"] == "revocation_pending"
    assert account["session_ciphertext"] == "encrypted-recovery-envelope"
    assert await database.get_challenge_by_browser_hash("not-redeemed") is None

    await database.mark_account_revoked(owner_id, account_id)
    assert await database.get_account(owner_id) is None


@pytest.mark.asyncio
async def test_revocation_pending_accounts_are_separate_from_active_accounts(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    account_id = await database.create_pending_account(owner_id)
    await database.store_auth_recovery_session(
        owner_id, account_id, 111222333, "encrypted-session", "test-key"
    )

    assert await database.get_active_accounts() == []
    pending = await database.get_revocation_pending_accounts()
    assert len(pending) == 1
    assert pending[0]["id"] == account_id


@pytest.mark.asyncio
async def test_reauth_transition_cannot_overwrite_pending_revocation(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    account_id = await database.create_pending_account(owner_id)
    challenge_id, _ = await database.create_challenge(owner_id, account_id, "token-hash", 300)
    await database.store_auth_recovery_session(
        owner_id, account_id, 111222333, "ciphertext", "test-key"
    )
    await database.complete_authentication(
        owner_id, account_id, challenge_id, 111222333, "ciphertext", "test-key"
    )
    await database.mark_revocation_pending(owner_id, account_id)
    await database.mark_account_reauth_required(account_id)

    account = await database.get_account(owner_id)
    assert account["status"] == "revocation_pending"


@pytest.mark.asyncio
async def test_failed_reauthentication_preserves_account_and_service_row(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    account_id = await database.create_pending_account(owner_id)
    challenge_id, _ = await database.create_challenge(owner_id, account_id, "first-token", 300)
    await database.store_auth_recovery_session(
        owner_id, account_id, 111222333, "first-ciphertext", "test-key"
    )
    await database.complete_authentication(
        owner_id, account_id, challenge_id, 111222333, "first-ciphertext", "test-key"
    )
    await database.mark_account_reauth_required(account_id)

    reused_account_id = await database.create_pending_account(owner_id)
    assert reused_account_id == account_id
    account = await database.get_account(owner_id)
    assert account["status"] == "reauth_required"

    # Deleting a new pending-auth row must not delete a reused reauthentication row.
    await database.delete_pending_account(owner_id, account_id)
    account = await database.get_account(owner_id)
    assert account is not None
    assert account["status"] == "reauth_required"
    assert await database.get_service_state(owner_id) is not None
