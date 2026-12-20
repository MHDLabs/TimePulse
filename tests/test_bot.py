"""Regression tests for private-chat access resolution and bot UI contracts."""

from types import SimpleNamespace

import pytest

from timepulse.bot import TimePulseBot, contact_keyboard, main_keyboard


class FakeDatabase:
    def __init__(self, users=None):
        self.users = users or {}
        self.lookup_ids = []
        self.registrations = []

    async def get_user_by_telegram_id(self, telegram_id):
        self.lookup_ids.append(telegram_id)
        return self.users.get(telegram_id)

    async def get_or_create_user(self, telegram_id, owner_telegram_id):
        self.registrations.append((telegram_id, owner_telegram_id))
        return 700 + telegram_id


def make_bot(database, owner_telegram_id=111222333):
    bot = object.__new__(TimePulseBot)
    bot.database = database
    bot.settings = SimpleNamespace(owner_telegram_id=owner_telegram_id)
    return bot


def message(sender_id, chat_type="private"):
    return SimpleNamespace(
        chat=SimpleNamespace(type=chat_type),
        from_user=SimpleNamespace(id=sender_id),
    )


@pytest.mark.asyncio
async def test_user_id_resolves_the_sender_to_their_own_internal_profile():
    database = FakeDatabase({444555666: {"id": 29, "status": "active"}})
    bot = make_bot(database)

    resolved = await bot._user_id(message(444555666))

    assert resolved == 29
    assert database.lookup_ids == [444555666]
    assert database.registrations == []


@pytest.mark.asyncio
async def test_unknown_user_is_not_registered_without_explicit_registration_flow():
    database = FakeDatabase()
    bot = make_bot(database)

    resolved = await bot._user_id(message(444555666), register=False)

    assert resolved is None
    assert database.registrations == []


@pytest.mark.asyncio
async def test_start_registration_uses_sender_identity_and_configured_owner():
    database = FakeDatabase()
    bot = make_bot(database, owner_telegram_id=111222333)

    resolved = await bot._user_id(message(444555666), register=True)

    assert resolved == 700 + 444555666
    assert database.registrations == [(444555666, 111222333)]


@pytest.mark.asyncio
async def test_group_messages_are_rejected_before_database_lookup_or_registration():
    database = FakeDatabase()
    bot = make_bot(database)

    resolved = await bot._user_id(message(444555666, chat_type="group"), register=True)

    assert resolved is None
    assert database.lookup_ids == []
    assert database.registrations == []


@pytest.mark.asyncio
async def test_callback_query_resolves_its_sender_not_the_message_author():
    database = FakeDatabase({444555666: {"id": 29, "status": "active"}})
    bot = make_bot(database)
    callback = SimpleNamespace(
        message=message(111222333),
        from_user=SimpleNamespace(id=444555666),
    )

    resolved = await bot._user_id(callback)

    assert resolved == 29
    assert database.lookup_ids == [444555666]


def callback_data(keyboard):
    return [
        button.callback_data
        for row in keyboard.inline_keyboard
        for button in row
        if button.callback_data is not None
    ]


def test_main_keyboard_exposes_only_connect_and_help_when_disconnected():
    keyboard = main_keyboard(connected=False, service_enabled=False)

    assert callback_data(keyboard) == ["connect", "help"]


def test_main_keyboard_switches_service_action_based_on_current_state():
    enabled = main_keyboard(connected=True, service_enabled=True)
    disabled = main_keyboard(connected=True, service_enabled=False)

    assert "service:off" in callback_data(enabled)
    assert "service:on" not in callback_data(enabled)
    assert "service:on" in callback_data(disabled)
    assert "service:off" not in callback_data(disabled)


def test_main_keyboard_keeps_revocation_retry_available_without_connect_action():
    keyboard = main_keyboard(
        connected=False,
        service_enabled=False,
        revocation_pending=True,
    )
    actions = callback_data(keyboard)

    assert actions == ["disconnect", "help"]
    assert "connect" not in actions


def test_contact_keyboard_requests_a_telegram_contact():
    keyboard = contact_keyboard()

    button = keyboard.keyboard[0][0]
    assert button.request_contact is True



def test_owner_main_menu_exposes_user_management_only_for_owner():
    owner = main_keyboard(False, False, is_owner=True)
    member = main_keyboard(False, False, is_owner=False)

    assert "admin:users:0" in callback_data(owner)
    assert "admin:users:0" not in callback_data(member)


def test_admin_user_keyboard_only_offers_member_state_transitions():
    from timepulse.bot import admin_user_keyboard

    active_member = admin_user_keyboard({"id": 29, "role": "member", "status": "active"})
    suspended_member = admin_user_keyboard({"id": 30, "role": "member", "status": "suspended"})
    owner = admin_user_keyboard({"id": 1, "role": "owner", "status": "active"})

    assert "admin:status:29:suspended" in callback_data(active_member)
    assert "admin:status:30:active" in callback_data(suspended_member)
    assert not any(action.startswith("admin:status:") for action in callback_data(owner))



@pytest.mark.asyncio
async def test_only_active_owner_profile_passes_owner_authorization():
    class FakeDatabase:
        def __init__(self, users):
            self.users = users

        async def get_user_by_id(self, user_id):
            return self.users.get(user_id)

    bot = object.__new__(TimePulseBot)
    bot.database = FakeDatabase(
        {
            1: {"id": 1, "role": "owner", "status": "active"},
            2: {"id": 2, "role": "member", "status": "active"},
            3: {"id": 3, "role": "owner", "status": "suspended"},
        }
    )

    assert await bot._is_owner(1) is True
    assert await bot._is_owner(2) is False
    assert await bot._is_owner(3) is False
    assert await bot._is_owner(999) is False
