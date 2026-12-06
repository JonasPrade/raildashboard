"""Tests for the /api/v1/auth/session endpoint."""
from __future__ import annotations

from dashboard_backend.core.security import _SESSION_COOKIE, create_session_token
from dashboard_backend.schemas.users import UserRole


# ---------------------------------------------------------------------------
# POST /api/v1/auth/session — login
# ---------------------------------------------------------------------------


def test_login_success_sets_cookie(client, create_user):
    create_user("alice", "correct123", UserRole.viewer)

    resp = client.post(
        "/api/v1/auth/session",
        json={"username": "alice", "password": "correct123"},
    )
    assert resp.status_code == 204
    assert _SESSION_COOKIE in resp.cookies


def test_login_wrong_password(client, create_user):
    create_user("alice", "correct123", UserRole.viewer)

    resp = client.post(
        "/api/v1/auth/session",
        json={"username": "alice", "password": "wrong"},
    )
    assert resp.status_code == 401


def test_login_unknown_user(client):
    resp = client.post(
        "/api/v1/auth/session",
        json={"username": "nobody", "password": "anything"},
    )
    assert resp.status_code == 401


def test_login_missing_fields(client):
    resp = client.post("/api/v1/auth/session", json={"username": "alice"})
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# DELETE /api/v1/auth/session — logout
# ---------------------------------------------------------------------------


def test_logout_without_session_returns_401(client):
    resp = client.delete("/api/v1/auth/session")
    assert resp.status_code == 401


def test_logout_with_valid_session(client, create_user):
    user = create_user("alice", "pass123", UserRole.viewer)
    token = create_session_token(user)

    resp = client.delete(
        "/api/v1/auth/session",
        cookies={_SESSION_COOKIE: token},
    )
    assert resp.status_code == 204


# ---------------------------------------------------------------------------
# Failed-login limit and password-bound sessions
# ---------------------------------------------------------------------------


def _login(client, username, password):
    return client.post("/api/v1/auth/session", json={"username": username, "password": password})


def test_login_is_limited_after_repeated_failures(client, create_user):
    from dashboard_backend.core.login_throttle import MAX_FAILURES

    create_user("alice", "correct123", UserRole.viewer)
    for _ in range(MAX_FAILURES):
        assert _login(client, "alice", "wrong").status_code == 401

    blocked = _login(client, "alice", "correct123")
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    # other user names are not affected
    assert _login(client, "bob", "wrong").status_code == 401


def test_successful_login_clears_failures(client, create_user):
    from dashboard_backend.core.login_throttle import MAX_FAILURES

    create_user("alice", "correct123", UserRole.viewer)
    for _ in range(MAX_FAILURES - 1):
        assert _login(client, "alice", "wrong").status_code == 401
    assert _login(client, "alice", "correct123").status_code == 204
    for _ in range(MAX_FAILURES - 1):
        assert _login(client, "alice", "wrong").status_code == 401
    assert _login(client, "alice", "correct123").status_code == 204


def test_session_ends_with_password_change(client, create_user, db_session):
    from dashboard_backend.core.security import hash_password
    from dashboard_backend.crud import users as users_crud

    user = create_user("alice", "pass123", UserRole.viewer)
    token = create_session_token(user)
    cookies = {_SESSION_COOKIE: token}

    users_crud.update_password(db_session, user, hash_password("new-pass-456"))

    assert client.delete("/api/v1/auth/session", cookies=cookies).status_code == 401
    fresh = create_session_token(user)
    assert client.delete("/api/v1/auth/session", cookies={_SESSION_COOKIE: fresh}).status_code == 204
