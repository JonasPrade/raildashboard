from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
from collections.abc import Iterable

from fastapi import Cookie, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBasic, HTTPBasicCredentials, HTTPBearer
from typing import Optional
from fastapi.params import Depends as DependsParam
from sqlalchemy.orm import Session

from dashboard_backend.crud import api_keys as api_keys_crud
from dashboard_backend.crud import users as users_crud
from dashboard_backend.database import get_db


_ITERATIONS = 390_000


def _derive_key(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS, dklen=32)


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC with a random salt."""

    salt = os.urandom(16)
    key = _derive_key(password, salt)
    return f"{base64.b64encode(salt).decode()}:{base64.b64encode(key).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Validate a password against the stored hash value."""

    try:
        salt_b64, key_b64 = stored_hash.split(":", 1)
        salt = base64.b64decode(salt_b64.encode())
        expected_key = base64.b64decode(key_b64.encode())
    except (ValueError, TypeError, base64.binascii.Error):
        return False

    derived_key = _derive_key(password, salt)
    return hmac.compare_digest(derived_key, expected_key)


# --- Short-lived Basic-auth credential cache (#92, option b) -----------------
#
# Every HTTP-Basic request re-ran PBKDF2 with 390k iterations (~100-300 ms CPU).
# After one successful full verification the credentials are remembered for a
# few minutes as an HMAC fingerprint keyed with a random per-process secret:
# useless outside this process, gone on restart, and the stored hash is part of
# the fingerprint so a password change invalidates the entry immediately.
# Stored password hashes stay at 390k iterations — only the per-request
# re-verification is skipped.

_BASIC_CACHE_TTL_SECONDS = 300
_BASIC_CACHE_MAX_ENTRIES = 1024
_basic_cache_key = os.urandom(32)
_basic_cache: dict[str, tuple[float, bytes]] = {}  # username -> (expiry, fingerprint)


def _credential_fingerprint(username: str, password: str, stored_hash: str) -> bytes:
    message = f"{username}\x00{password}\x00{stored_hash}".encode("utf-8")
    return hmac.new(_basic_cache_key, message, hashlib.sha256).digest()


def _verify_password_cached(username: str, password: str, stored_hash: str) -> bool:
    now = time.monotonic()
    fingerprint = _credential_fingerprint(username, password, stored_hash)
    cached = _basic_cache.get(username)
    if cached is not None and cached[0] > now and hmac.compare_digest(cached[1], fingerprint):
        return True
    # Full PBKDF2 verification; failed attempts never touch existing entries
    # (a wrong password must not evict a legitimate cached credential).
    if not verify_password(password, stored_hash):
        return False
    if len(_basic_cache) >= _BASIC_CACHE_MAX_ENTRIES:
        expired = [name for name, (expiry, _) in _basic_cache.items() if expiry <= now]
        for name in expired:
            _basic_cache.pop(name, None)
        if len(_basic_cache) >= _BASIC_CACHE_MAX_ENTRIES:
            _basic_cache.clear()
    _basic_cache[username] = (now + _BASIC_CACHE_TTL_SECONDS, fingerprint)
    return True


def _authenticate(credentials: HTTPBasicCredentials, db: Session):
    user = users_crud.get_user_by_username(db, credentials.username)
    if not user or not _verify_password_cached(
        credentials.username, credentials.password, user.hashed_password
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return user


def _authenticate_api_key(credentials: HTTPAuthorizationCredentials, db: Session):
    api_key = api_keys_crud.authenticate_token(db, credentials.credentials)
    if api_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return api_key


def _reject_api_key(bearer: Optional[HTTPAuthorizationCredentials]) -> None:
    """Key management must not be reachable with a key (no self-escalation path)."""

    if bearer is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="API keys cannot be used for this endpoint",
        )


def _with_permissions(user, permissions: Iterable[str]):
    """Attach the request's effective capability set to the returned user.

    Session and Basic auth carry the role's set (admin → every catalog key);
    key auth carries the owner's set intersected with the key's scopes, with
    no admin bypass. Endpoints check it via ``has_effective_permission``.
    """

    user.request_permissions = frozenset(permissions)
    return user


def has_effective_permission(principal, key: str) -> bool:
    """Whether the authenticated principal holds ``key`` for this request.

    Use this in endpoints instead of ``User.has_permission``, which ignores
    API-key scopes and lets admin keys bypass them.
    """

    granted = getattr(principal, "request_permissions", None)
    if granted is None:
        granted = principal.effective_permissions
    return key in granted


def require_permission(*keys: str, allow_api_key: bool = True):
    """FastAPI dependency: require the authenticated user to hold every given
    capability key.

    Accepts a bearer API key, a session cookie or HTTP Basic credentials (in
    that order). The ``admin`` system role bypasses the check (see
    ``User.has_permission``) — except for API-key requests, whose capabilities
    are the owner's set intersected with the key's scopes.
    Not authenticated → 401; authenticated but missing a capability → 403.
    ``allow_api_key=False`` rejects key requests with 403.
    """

    required_keys = tuple(keys)

    def dependency(
        session: Optional[str] = Cookie(default=None, alias=_SESSION_COOKIE),
        credentials: Optional[HTTPBasicCredentials] = Depends(_optional_security),
        bearer: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
        db: Session = Depends(get_db),
    ):
        if bearer is not None:
            if not allow_api_key:
                _reject_api_key(bearer)
            api_key = _authenticate_api_key(bearer, db)
            granted = api_keys_crud.effective_key_permissions(api_key)
            if any(key not in granted for key in required_keys):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Not enough privileges",
                )
            return _with_permissions(api_key.user, granted)

        user = None
        if session:
            user = user_for_session_token(session, db)
        if user is None and credentials:
            user = _authenticate(credentials, db)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
            )
        for key in required_keys:
            if not user.has_permission(key):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Not enough privileges",
                )
        return _with_permissions(user, user.effective_permissions)

    dependency.__is_role_dependency__ = True  # type: ignore[attr-defined]
    dependency.__required_permissions__ = required_keys  # type: ignore[attr-defined]
    return dependency


_SESSION_COOKIE = "session"
_SESSION_MAX_AGE = 7 * 24 * 3600  # 7 days in seconds


def _get_secret_key() -> bytes:
    from dashboard_backend.core.config import settings  # local import to avoid circular
    return settings.session_secret_key.encode("utf-8")


def _password_stamp(hashed_password: str) -> str:
    """Short fingerprint of the stored password hash, carried in the session token.

    A password change alters the hash and thereby ends every session issued before it.
    """
    return hashlib.sha256(hashed_password.encode("utf-8")).hexdigest()[:16]


def create_session_token(user) -> str:
    """Return a signed session token: base64url(payload).base64url(signature).

    The payload is ``<user id>:<issued at>:<password stamp>``.
    """
    payload = f"{user.id}:{int(time.time())}:{_password_stamp(user.hashed_password)}".encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")
    sig = hmac.new(_get_secret_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode("ascii")
    return f"{payload_b64}.{sig_b64}"


def verify_session_token(token: str) -> tuple[int, str] | None:
    """Verify signature and expiry. Returns (user_id, password stamp) or None."""
    try:
        payload_b64, sig_b64 = token.rsplit(".", 1)
    except ValueError:
        return None

    expected_sig = hmac.new(_get_secret_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    expected_sig_b64 = base64.urlsafe_b64encode(expected_sig).rstrip(b"=").decode("ascii")
    if not hmac.compare_digest(sig_b64, expected_sig_b64):
        return None

    try:
        padding = 4 - len(payload_b64) % 4
        payload = base64.urlsafe_b64decode(payload_b64 + "=" * padding).decode("utf-8")
        user_id_str, ts_str, stamp = payload.split(":", 2)
        user_id = int(user_id_str)
        ts = int(ts_str)
    except (ValueError, UnicodeDecodeError):
        return None

    if time.time() - ts > _SESSION_MAX_AGE:
        return None

    return user_id, stamp


def user_for_session_token(token: str, db: Session):
    """Return the user a valid session token belongs to, else None.

    The token must match the user's current password stamp, so tokens issued
    before a password change no longer work.
    """
    verified = verify_session_token(token)
    if verified is None:
        return None
    user_id, stamp = verified
    user = users_crud.get_user_by_id(db, user_id)
    if user is None or not hmac.compare_digest(stamp, _password_stamp(user.hashed_password)):
        return None
    return user


def require_session():
    """FastAPI dependency: reads session cookie, returns User or raises 401."""
    def dependency(
        session: str | None = Cookie(default=None, alias=_SESSION_COOKIE),
        db: Session = Depends(get_db),
    ):
        if not session:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
        user = user_for_session_token(session, db)
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session")
        return user

    return dependency


_optional_security = HTTPBasic(auto_error=False)
_optional_bearer = HTTPBearer(auto_error=False)


def require_auth(allow_api_key: bool = True):
    """FastAPI dependency: accepts a bearer API key, a session cookie or HTTP
    Basic Auth. ``allow_api_key=False`` rejects key requests with 403."""
    def dependency(
        session: Optional[str] = Cookie(default=None, alias=_SESSION_COOKIE),
        credentials: Optional[HTTPBasicCredentials] = Depends(_optional_security),
        bearer: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
        db: Session = Depends(get_db),
    ):
        if bearer is not None:
            if not allow_api_key:
                _reject_api_key(bearer)
            api_key = _authenticate_api_key(bearer, db)
            return _with_permissions(api_key.user, api_keys_crud.effective_key_permissions(api_key))
        if session:
            user = user_for_session_token(session, db)
            if user:
                return _with_permissions(user, user.effective_permissions)
        if credentials:
            user = _authenticate(credentials, db)
            return _with_permissions(user, user.effective_permissions)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    return dependency


def optional_auth():
    """FastAPI dependency for public reads that show more to signed-in users:
    returns the User, or None for anonymous visitors. An expired session counts
    as anonymous; wrong Basic credentials or an invalid API key still fail."""
    authenticate = require_auth()

    def dependency(
        session: Optional[str] = Cookie(default=None, alias=_SESSION_COOKIE),
        credentials: Optional[HTTPBasicCredentials] = Depends(_optional_security),
        bearer: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
        db: Session = Depends(get_db),
    ):
        if bearer is None and credentials is None and not session:
            return None
        try:
            return authenticate(session=session, credentials=credentials, bearer=bearer, db=db)
        except HTTPException:
            if bearer is not None or credentials is not None:
                raise
            return None

    return dependency


def has_role_dependency(dependency) -> bool:
    return getattr(dependency, "__is_role_dependency__", False)


def ensure_authenticated_dependency(dependencies: Iterable[DependsParam]) -> bool:
    for dep in dependencies:
        if isinstance(dep, DependsParam) and has_role_dependency(dep.dependency):
            return True
    return False

