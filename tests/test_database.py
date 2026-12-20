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


@pytest.mark.asyncio
async def test_multiple_users_register_and_keep_accounts_and_services_isolated(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    member_id = await database.get_or_create_user(444555666, 111222333)

    assert member_id != owner_id
    assert await database.get_or_create_user(444555666, 111222333) == member_id
    assert (await database.get_user_by_telegram_id(444555666))["role"] == "member"

    owner_account = await database.create_pending_account(owner_id)
    member_account = await database.create_pending_account(member_id)

    owner_challenge, _ = await database.create_challenge(
        owner_id, owner_account, "owner-token", 300
    )
    member_challenge, _ = await database.create_challenge(
        member_id, member_account, "member-token", 300
    )

    await database.store_auth_recovery_session(
        owner_id, owner_account, 111222333, "owner-ciphertext", "test-key"
    )
    await database.complete_authentication(
        owner_id, owner_account, owner_challenge, 111222333, "owner-ciphertext", "test-key"
    )
    await database.store_auth_recovery_session(
        member_id, member_account, 444555666, "member-ciphertext", "test-key"
    )
    await database.complete_authentication(
        member_id, member_account, member_challenge, 444555666, "member-ciphertext", "test-key"
    )

    assert (await database.get_account(owner_id))["telegram_user_id"] == 111222333
    assert (await database.get_account(member_id))["telegram_user_id"] == 444555666

    assert await database.set_service_enabled(member_id, True)
    owner_service = await database.get_service_state(owner_id)
    member_service = await database.get_service_state(member_id)
    assert owner_service["enabled"] == 0
    assert member_service["enabled"] == 1

    due = await database.get_due_services("9999-12-31T23:59:59+00:00")
    assert len(due) == 1
    assert due[0]["user_id"] == member_id
    assert due[0]["account_id"] == member_account


@pytest.mark.asyncio
async def test_users_cannot_claim_another_users_telegram_identity(database) -> None:
    owner_id = await database.bootstrap_owner(111222333)
    member_id = await database.get_or_create_user(444555666, 111222333)

    with pytest.raises(DatabaseError):
        await database.get_or_create_user(111222333, 999888777)

    assert (await database.get_user_by_id(owner_id))["role"] == "owner"
    assert (await database.get_user_by_id(member_id))["role"] == "member"



@pytest.mark.asyncio
async def test_platform_settings_default_to_open_registration_and_unlimited_members(database):
    settings = await database.get_platform_settings()

    assert settings["registration_enabled"] is True
    assert settings["max_members"] is None
    assert await database.count_members() == 0


@pytest.mark.asyncio
async def test_owner_can_register_even_when_public_registration_is_closed(database):
    await database.set_registration_enabled(False)

    owner_id = await database.get_or_create_user(111222333, 111222333)

    assert (await database.get_user_by_id(owner_id))["role"] == "owner"
    assert (await database.get_platform_settings())["registration_enabled"] is False


@pytest.mark.asyncio
async def test_closed_registration_blocks_new_members_but_keeps_existing_members(database):
    first_member = await database.get_or_create_user(444555666, 111222333)
    await database.set_registration_enabled(False)

    assert await database.get_or_create_user(444555666, 111222333) == first_member
    with pytest.raises(DatabaseError, match="ثبت‌نام کاربران جدید"):
        await database.get_or_create_user(777888999, 111222333)


@pytest.mark.asyncio
async def test_member_limit_counts_suspended_members_and_prevents_new_registration(database):
    member_id = await database.get_or_create_user(444555666, 111222333)
    await database.set_member_limit(1)

    assert await database.set_managed_user_status(member_id, "suspended") is True
    with pytest.raises(DatabaseError, match="ظرفیت ثبت‌نام"):
        await database.get_or_create_user(777888999, 111222333)

    await database.set_member_limit(None)
    assert await database.get_or_create_user(777888999, 111222333) > 0


@pytest.mark.asyncio
async def test_suspending_member_stops_services_and_cancels_pending_auth(database):
    owner_id = await database.bootstrap_owner(111222333)
    member_id = await database.get_or_create_user(444555666, 111222333)
    account_id = await database.create_pending_account(member_id)
    challenge_id, _ = await database.create_challenge(
        member_id, account_id, "pending-member-challenge", 300
    )
    await database.store_auth_recovery_session(
        member_id, account_id, 444555666, "member-ciphertext", "test-key"
    )
    await database.complete_authentication(
        member_id,
        account_id,
        challenge_id,
        444555666,
        "member-ciphertext",
        "test-key",
    )
    assert await database.set_service_enabled(member_id, True) is True
    pending_challenge_id, _ = await database.create_challenge(
        member_id, account_id, "pending-after-connect", 300
    )

    assert await database.set_managed_user_status(member_id, "suspended") is True

    user = await database.get_user_by_id(member_id)
    service = await database.get_service_state(member_id)
    challenge = await database.fetch_one(
        "SELECT status FROM auth_challenges WHERE id = ?", (pending_challenge_id,)
    )
    assert user["status"] == "suspended"
    assert service["enabled"] == 0
    assert service["status"] == "paused"
    assert challenge["status"] == "cancelled"
    assert await database.get_due_services("9999-12-31T23:59:59+00:00") == []
    assert await database.set_managed_user_status(owner_id, "suspended") is False


@pytest.mark.asyncio
async def test_suspended_user_cannot_complete_an_in_flight_authentication(database):
    member_id = await database.get_or_create_user(444555666, 111222333)
    account_id = await database.create_pending_account(member_id)
    challenge_id, _ = await database.create_challenge(
        member_id, account_id, "member-auth-challenge", 300
    )
    await database.store_auth_recovery_session(
        member_id, account_id, 444555666, "member-ciphertext", "test-key"
    )
    assert await database.set_managed_user_status(member_id, "suspended") is True

    with pytest.raises(DatabaseError, match="Pending account disappeared"):
        await database.complete_authentication(
            member_id,
            account_id,
            challenge_id,
            444555666,
            "member-ciphertext",
            "test-key",
        )


@pytest.mark.asyncio
async def test_admin_user_listing_returns_operational_metadata_without_session_secrets(database):
    owner_id = await database.bootstrap_owner(111222333)
    member_id = await database.get_or_create_user(444555666, 111222333)

    page = await database.list_managed_users(limit=8, offset=0)
    detail = await database.get_managed_user(member_id)

    assert [user["role"] for user in page] == ["owner", "member"]
    assert detail["id"] == member_id
    assert detail["telegram_user_id"] == 444555666
    assert "session_ciphertext" not in detail
    assert await database.count_members() == 1
    owner = await database.get_managed_user(owner_id)
    assert owner["role"] == "owner"


@pytest.mark.asyncio
async def test_owner_cannot_be_suspended_and_invalid_member_status_is_rejected(database):
    owner_id = await database.bootstrap_owner(111222333)

    assert await database.set_managed_user_status(owner_id, "suspended") is False
    with pytest.raises(ValueError):
        await database.set_managed_user_status(owner_id, "deleted")



@pytest.mark.asyncio
async def test_reactivating_member_does_not_restart_their_service(database):
    member_id = await database.get_or_create_user(444555666, 111222333)
    account_id = await database.create_pending_account(member_id)
    challenge_id, _ = await database.create_challenge(
        member_id, account_id, "reactivation-challenge", 300
    )
    await database.store_auth_recovery_session(
        member_id, account_id, 444555666, "member-ciphertext", "test-key"
    )
    await database.complete_authentication(
        member_id,
        account_id,
        challenge_id,
        444555666,
        "member-ciphertext",
        "test-key",
    )
    await database.set_service_enabled(member_id, True)
    await database.set_managed_user_status(member_id, "suspended")

    assert await database.set_managed_user_status(member_id, "active") is True
    service = await database.get_service_state(member_id)
    assert service["enabled"] == 0
    assert service["status"] == "paused"



@pytest.mark.asyncio
async def test_suspended_member_session_is_preserved_but_excluded_from_active_restore(database):
    member_id = await database.get_or_create_user(444555666, 111222333)
    account_id = await database.create_pending_account(member_id)
    challenge_id, _ = await database.create_challenge(
        member_id, account_id, "suspended-session", 300
    )
    await database.store_auth_recovery_session(
        member_id, account_id, 444555666, "encrypted-member-session", "test-key"
    )
    await database.complete_authentication(
        member_id,
        account_id,
        challenge_id,
        444555666,
        "encrypted-member-session",
        "test-key",
    )

    assert await database.set_managed_user_status(member_id, "suspended") is True

    assert await database.get_active_accounts() == []
    stored = await database.get_account_by_id(account_id)
    assert stored["status"] == "active"
    assert stored["user_status"] == "suspended"
    assert stored["session_ciphertext"] == "encrypted-member-session"


@pytest.mark.asyncio
async def test_suspended_member_cannot_redeem_or_resume_browser_authentication(database):
    member_id = await database.get_or_create_user(444555666, 111222333)
    account_id = await database.create_pending_account(member_id)
    challenge_id, _ = await database.create_challenge(
        member_id, account_id, "suspended-link-hash", 300
    )

    assert await database.set_managed_user_status(member_id, "suspended") is True

    assert await database.redeem_challenge(
        "suspended-link-hash", "browser-session-hash"
    ) is None
    assert await database.get_challenge_by_browser_hash("browser-session-hash") is None
    row = await database.fetch_one(
        "SELECT status FROM auth_challenges WHERE id = ?", (challenge_id,)
    )
    assert row["status"] == "cancelled"
