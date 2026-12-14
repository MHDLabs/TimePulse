"""Browser authentication state translation regression tests."""

import pytest

from timepulse.web_auth import _browser_state_after_code


@pytest.mark.parametrize(
    ("auth_state", "browser_state"),
    [
        ("password_required", "password"),
        ("code", "code"),
        ("password", "password"),
        ("finishing", "finishing"),
        ("completed", "completed"),
    ],
)
def test_browser_state_matches_authentication_service_state(auth_state, browser_state):
    assert _browser_state_after_code(auth_state) == browser_state
