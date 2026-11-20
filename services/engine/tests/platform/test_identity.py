"""Authentication, storage of credentials, and what the database does not hold."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.platform.identity import (
    AGENT_HEARTBEAT_TTL,
    SESSION_TTL,
    Conflict,
    IdentityError,
    Store,
    hash_password,
    verify_password,
)

PASSWORD = "correct-horse-battery"


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "platform.db")


def test_a_password_is_stored_as_a_salted_scrypt_digest():
    stored = hash_password(PASSWORD)
    assert stored.startswith("scrypt$")
    assert PASSWORD not in stored
    assert verify_password(PASSWORD, stored)
    assert not verify_password(PASSWORD + "x", stored)
    # A different salt every time, so two equal passwords never look equal.
    assert hash_password(PASSWORD) != stored


def test_a_short_password_is_refused_rather_than_stretched():
    with pytest.raises(IdentityError):
        hash_password("short")


def test_a_malformed_stored_password_verifies_nothing():
    for broken in ("", "scrypt$bad", "bcrypt$1$2$3$4$5", "scrypt$a$b$c$d$e"):
        assert not verify_password(PASSWORD, broken)


def test_no_credential_is_recoverable_from_the_database(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    session = store.issue_session(user_id, now)
    code = store.create_enrollment(user_id, "host", now)
    issued = store.redeem_enrollment(code, "device-abcdefghijklmnop", now)
    raw = Path(store.path).read_bytes()
    for secret in (PASSWORD, session, code, issued["agent_token"]):
        assert secret.encode() not in raw


def test_a_wrong_password_and_an_unknown_account_are_the_same_refusal(store: Store):
    now = datetime.now(UTC)
    store.create_user("person@example.test", PASSWORD, now)
    with pytest.raises(IdentityError) as wrong:
        store.login("person@example.test", "not-the-password", now)
    with pytest.raises(IdentityError) as unknown:
        store.login("nobody@example.test", PASSWORD, now)
    assert str(wrong.value) == str(unknown.value)


def test_an_email_is_normalized_and_claimed_once(store: Store):
    now = datetime.now(UTC)
    store.create_user("  Person@Example.Test ", PASSWORD, now)
    with pytest.raises(Conflict):
        store.create_user("person@example.test", PASSWORD, now)
    assert store.login("PERSON@EXAMPLE.TEST", PASSWORD, now)


def test_an_invalid_email_is_refused(store: Store):
    now = datetime.now(UTC)
    for address in ("", "nobody", "no body@example.test", "a@b", "a@@b.test"):
        with pytest.raises(IdentityError):
            store.create_user(address, PASSWORD, now)


def test_a_session_expires_on_its_own(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    token = store.issue_session(user_id, now)
    assert store.session_principal(token, now) is not None
    assert store.session_principal(token, now + SESSION_TTL + timedelta(seconds=1)) is None


def test_an_agent_token_needs_its_own_device(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    code = store.create_enrollment(user_id, "host", now)
    issued = store.redeem_enrollment(code, "device-abcdefghijklmnop", now)
    token = issued["agent_token"]
    assert store.agent_principal(token, "device-abcdefghijklmnop", now) is not None
    assert store.agent_principal(token, "device-qrstuvwxyz012345", now) is None
    assert store.agent_principal(token, "", now) is None
    assert store.agent_principal("", "device-abcdefghijklmnop", now) is None


def test_a_weak_device_fingerprint_is_refused(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    for fingerprint in ("", "short", "device with spaces!!!!", "x" * 200):
        code = store.create_enrollment(user_id, "host", now)
        with pytest.raises(IdentityError):
            store.redeem_enrollment(code, fingerprint, now)


def test_an_enrollment_code_expires(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    code = store.create_enrollment(user_id, "host", now)
    with pytest.raises(IdentityError):
        store.redeem_enrollment(code, "device-abcdefghijklmnop", now + timedelta(hours=1))


def test_a_revoked_device_may_be_re_enrolled_with_a_new_token(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    device = "device-abcdefghijklmnop"
    first = store.redeem_enrollment(store.create_enrollment(user_id, "host", now), device, now)
    assert store.revoke_agent(user_id, first["agent_id"])
    assert store.agent_principal(first["agent_token"], device, now) is None
    second = store.redeem_enrollment(store.create_enrollment(user_id, "host", now), device, now)
    assert second["agent_token"] != first["agent_token"]
    assert store.agent_principal(second["agent_token"], device, now) is not None
    # The old token stays dead; re-enrolling a host is not reviving a token.
    assert store.agent_principal(first["agent_token"], device, now) is None


def test_the_same_live_device_cannot_be_enrolled_twice(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    device = "device-abcdefghijklmnop"
    store.redeem_enrollment(store.create_enrollment(user_id, "host", now), device, now)
    with pytest.raises(Conflict):
        store.redeem_enrollment(store.create_enrollment(user_id, "host", now), device, now)


def test_an_agent_is_reported_not_reporting_once_its_heartbeat_expires(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    issued = store.redeem_enrollment(
        store.create_enrollment(user_id, "host", now), "device-abcdefghijklmnop", now
    )
    store.heartbeat(issued["agent_id"], "RUNNING", now)
    assert store.agents(user_id, now)[0]["state"] == "LIVE"
    later = now + AGENT_HEARTBEAT_TTL + timedelta(seconds=1)
    assert store.agents(user_id, later)[0]["state"] == "NOT_REPORTING"
    # Only a prefix of the host fingerprint is ever echoed back.
    assert store.agents(user_id, now)[0]["device"] == "device-abcde"


def test_an_account_has_a_bounded_number_of_live_agents(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    for index in range(4):
        store.redeem_enrollment(
            store.create_enrollment(user_id, "host", now), f"device-{index}-abcdefghij", now
        )
    with pytest.raises(Conflict):
        store.create_enrollment(user_id, "host", now)


def test_a_budget_is_spent_and_then_refuses(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    window = timedelta(minutes=10)
    assert all(store.spend(user_id, "analysis", 3, window, now) for _ in range(3))
    assert not store.spend(user_id, "analysis", 3, window, now)
    # It is a window, not a lifetime: once it has passed, the budget is fresh.
    assert store.spend(user_id, "analysis", 3, window, now + window + timedelta(seconds=1))


def test_budgets_are_per_account(store: Store):
    now = datetime.now(UTC)
    first = store.create_user("first@example.test", PASSWORD, now)
    second = store.create_user("second@example.test", PASSWORD, now)
    window = timedelta(minutes=10)
    assert store.spend(first, "analysis", 1, window, now)
    assert not store.spend(first, "analysis", 1, window, now)
    assert store.spend(second, "analysis", 1, window, now)


def test_a_disabled_account_authenticates_nothing(store: Store):
    now = datetime.now(UTC)
    user_id = store.create_user("person@example.test", PASSWORD, now)
    token = store.issue_session(user_id, now)
    issued = store.redeem_enrollment(
        store.create_enrollment(user_id, "host", now), "device-abcdefghijklmnop", now
    )
    with store.open() as db:
        db.execute("UPDATE users SET disabled=1 WHERE id=?", (user_id,))
    assert store.session_principal(token, now) is None
    assert store.agent_principal(issued["agent_token"], "device-abcdefghijklmnop", now) is None
    with pytest.raises(IdentityError):
        store.login("person@example.test", PASSWORD, now)


def test_a_user_id_outside_its_alphabet_resolves_to_nothing(store: Store):
    assert store.user("../../etc") is None
    assert store.user("") is None
    assert store.user("Z" * 32) is None


def test_sign_in_attempts_are_bounded_for_an_address_that_does_not_exist(client):
    """A wrong password must cost the attacker what a right one costs."""
    credentials = {"email": "nobody@example.test", "password": "guess-guess-guess"}
    refusals = set()
    for _ in range(25):
        refusals.add(client.post("/api/platform/auth/login", json=credentials).status_code)
    # Guessing is refused as unauthorized until the budget is spent, and then
    # the attempts themselves are refused.
    assert refusals == {401, 429}


def test_the_attempt_budget_does_not_say_whether_an_account_exists(client, account):
    other = {"email": "unknown@example.test", "password": "x" * 12}
    wrong = {"email": account.email, "password": "y" * 12}
    assert client.post("/api/platform/auth/login", json=other).status_code == 401
    assert client.post("/api/platform/auth/login", json=wrong).status_code == 401


def test_a_correct_password_still_signs_in_within_the_budget(client, account):
    answer = client.post(
        "/api/platform/auth/login",
        json={"email": account.email, "password": "correct-horse-battery"},
    )
    assert answer.status_code == 200
    assert answer.json()["email"] == account.email
