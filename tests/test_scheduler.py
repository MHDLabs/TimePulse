"""Regression tests for service scheduling, cooldowns and failure handling."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest

import timepulse.scheduler as scheduler_module
from timepulse.last_name_service import AccountNotReadyError
from timepulse.scheduler import ServiceScheduler


class FakeDatabase:
    def __init__(self, due=None, enabled=True):
        self.due = due or []
        self.enabled = enabled
        self.enabled_checks = []
        self.results = []
        self.reauth_accounts = []

    async def get_due_services(self, now):
        self.query_time = now
        return list(self.due)

    async def is_service_enabled(self, user_id, service_id):
        self.enabled_checks.append((user_id, service_id))
        return self.enabled

    async def mark_service_result(
        self, user_id, service_id, success, next_run_at, error_code=None
    ):
        self.results.append(
            (user_id, service_id, success, next_run_at, error_code)
        )

    async def mark_account_reauth_required(self, account_id):
        self.reauth_accounts.append(account_id)


class FakeLastNameService:
    def __init__(self, outcome="12:34"):
        self.outcome = outcome
        self.calls = []

    async def run(self, account_id):
        self.calls.append(account_id)
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def due_item(user_id=42, service_id="service-42", account_id="account-42"):
    return {
        "user_id": user_id,
        "id": service_id,
        "account_id": account_id,
    }


def make_scheduler(database, last_name):
    return ServiceScheduler(database, last_name, auth=None, clients=None)


@pytest.mark.asyncio
async def test_successful_due_service_records_result_for_owning_user():
    database = FakeDatabase(due=[due_item(user_id=73)])
    last_name = FakeLastNameService("12:34")
    scheduler = make_scheduler(database, last_name)

    await scheduler._run_due()

    assert database.enabled_checks == [(73, "service-42")]
    assert last_name.calls == ["account-42"]
    user_id, service_id, success, next_run_at, error_code = database.results[0]
    assert (user_id, service_id, success, error_code) == (73, "service-42", True, None)
    assert datetime.fromisoformat(next_run_at).tzinfo is not None


@pytest.mark.asyncio
async def test_disabled_service_is_skipped_without_running_or_recording_result():
    database = FakeDatabase(due=[due_item()], enabled=False)
    last_name = FakeLastNameService()
    scheduler = make_scheduler(database, last_name)

    await scheduler._run_due()

    assert last_name.calls == []
    assert database.results == []


@pytest.mark.asyncio
async def test_flood_wait_sets_a_service_specific_cooldown(monkeypatch):
    class FakeFloodWaitError(Exception):
        def __init__(self, request, seconds):
            self.request = request
            self.seconds = seconds

    monkeypatch.setattr(scheduler_module, "FloodWaitError", FakeFloodWaitError)
    database = FakeDatabase(due=[due_item()])
    last_name = FakeLastNameService(FakeFloodWaitError(None, 45))
    scheduler = make_scheduler(database, last_name)

    before = datetime.now(timezone.utc)
    await scheduler._run_due()
    after = datetime.now(timezone.utc)

    user_id, service_id, success, next_run_at, error_code = database.results[0]
    cooldown = datetime.fromisoformat(next_run_at)
    assert (user_id, service_id, success, error_code) == (
        42,
        "service-42",
        False,
        "telegram_flood_wait",
    )
    assert before.timestamp() + 40 <= cooldown.timestamp()
    assert cooldown.timestamp() <= after.timestamp() + 50


@pytest.mark.asyncio
async def test_unavailable_account_pauses_service_and_requires_reauthentication():
    database = FakeDatabase(due=[due_item()])
    last_name = FakeLastNameService(AccountNotReadyError())
    scheduler = make_scheduler(database, last_name)

    await scheduler._run_due()

    assert database.results == [
        (42, "service-42", False, None, "telegram_account_unavailable")
    ]
    assert database.reauth_accounts == ["account-42"]


@pytest.mark.asyncio
async def test_unexpected_service_failure_is_recorded_and_scheduled_for_retry():
    database = FakeDatabase(due=[due_item()])
    last_name = FakeLastNameService(RuntimeError("private diagnostic detail"))
    scheduler = make_scheduler(database, last_name)

    await scheduler._run_due()

    user_id, service_id, success, next_run_at, error_code = database.results[0]
    assert (user_id, service_id, success, error_code) == (
        42,
        "service-42",
        False,
        "telegram_operation_failed",
    )
    assert datetime.fromisoformat(next_run_at).tzinfo is not None


@pytest.mark.asyncio
async def test_scheduler_stops_processing_due_items_after_stop_is_requested():
    database = FakeDatabase(due=[due_item(), due_item(84, "service-84", "account-84")])
    last_name = FakeLastNameService()
    scheduler = make_scheduler(database, last_name)
    scheduler._stopping.set()

    await scheduler._run_due()

    assert last_name.calls == []
    assert database.results == []


@pytest.mark.asyncio
async def test_start_and_stop_manage_the_scheduler_task():
    database = FakeDatabase()
    last_name = FakeLastNameService()
    scheduler = make_scheduler(database, last_name)

    scheduler.start()
    first_task = scheduler._task
    scheduler.start()

    assert first_task is not None
    assert scheduler._task is first_task

    await scheduler.stop()

    assert scheduler._task is None
    assert first_task.done()
