"""
Auth helpers for WaLink.
- Passwords: PBKDF2-HMAC-SHA256 via stdlib hashlib (no bcrypt/C-extension
  dependency, so it installs cleanly on any Zeabur buildpack).
- Sessions: signed, timed cookies via itsdangerous. No server-side session
  store needed — the cookie itself carries the user id, signed so it can't
  be forged, and expires after SESSION_MAX_AGE.
"""
import os
import hashlib
import hmac
import secrets

from fastapi import Request, HTTPException
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

SECRET_KEY = os.environ.get("WALINK_SECRET_KEY")
if not SECRET_KEY:
    # Fine for local dev; ALWAYS set WALINK_SECRET_KEY in production
    # (Zeabur env vars) or every deploy invalidates all sessions.
    SECRET_KEY = "dev-only-insecure-secret-change-me"

COOKIE_NAME = "walink_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 30  # 30 days

_serializer = URLSafeTimedSerializer(SECRET_KEY, salt="walink-session")

PBKDF2_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, hex_digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(digest.hex(), hex_digest)
    except (ValueError, AttributeError):
        return False


def create_session_token(user_id: int) -> str:
    return _serializer.dumps({"uid": user_id})


def read_session_token(token: str) -> int | None:
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
        return data.get("uid")
    except (BadSignature, SignatureExpired):
        return None


def set_session_cookie(response, request: Request, user_id: int):
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_session_token(user_id),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


def clear_session_cookie(response):
    response.delete_cookie(COOKIE_NAME, path="/")


def get_current_user_id(request: Request) -> int:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(401, "Not logged in")
    user_id = read_session_token(token)
    if user_id is None:
        raise HTTPException(401, "Session expired, please log in again")
    return user_id
