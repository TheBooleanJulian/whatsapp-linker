"""
WaLink — self-hosted wa.link clone.
Create shortened WhatsApp click-to-chat links with editable messages
and click tracking. FastAPI + SQLite, Zeabur-ready.
"""
import os
import re
import sqlite3
import string
import random
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request, Depends, Response
from fastapi.responses import RedirectResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator, EmailStr

from auth import (
    hash_password,
    verify_password,
    set_session_cookie,
    clear_session_cookie,
    get_current_user_id,
)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
DATA_DIR = "/data" if os.path.isdir("/data") else os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(DATA_DIR, "walink.db")
BASE_URL = os.environ.get("WALINK_BASE_URL", "http://localhost:8000")
CODE_ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 6
RESERVED_CODES = {"api", "r", "static", "docs", "openapi.json", "redoc", "favicon.ico"}

app = FastAPI(title="WaLink")

# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------
@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                email          TEXT NOT NULL UNIQUE,
                password_hash  TEXT NOT NULL,
                created_at     TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS links (
                code        TEXT PRIMARY KEY,
                user_id     INTEGER NOT NULL DEFAULT 0,
                label       TEXT NOT NULL DEFAULT '',
                phone       TEXT NOT NULL,
                message     TEXT NOT NULL DEFAULT '',
                clicks      INTEGER NOT NULL DEFAULT 0,
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS click_events (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                code        TEXT NOT NULL,
                clicked_at  TEXT NOT NULL,
                FOREIGN KEY (code) REFERENCES links(code) ON DELETE CASCADE
            )
            """
        )
        # Migration: installs from before multi-user support won't have
        # user_id on links. Add it so existing rows don't break queries;
        # they'll be unowned (user_id 0) until manually reassigned.
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(links)").fetchall()]
        if "user_id" not in cols:
            conn.execute("ALTER TABLE links ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")


init_db()

# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class SignupPayload(BaseModel):
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def check_password_len(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class LoginPayload(BaseModel):
    email: EmailStr
    password: str


class LinkCreate(BaseModel):
    phone: str
    message: str = ""
    label: str = ""
    custom_code: str | None = None

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v)
        if len(digits) < 8:
            raise ValueError("Phone number must include country code, e.g. 6598566543")
        return digits

    @field_validator("custom_code")
    @classmethod
    def clean_code(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if not re.fullmatch(r"[A-Za-z0-9_-]{3,30}", v):
            raise ValueError("Custom code must be 3-30 chars: letters, numbers, - or _")
        if v.lower() in RESERVED_CODES:
            raise ValueError("That code is reserved, pick another")
        return v


class LinkUpdate(BaseModel):
    phone: str | None = None
    message: str | None = None
    label: str | None = None

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, v: str | None) -> str | None:
        if v is None:
            return None
        digits = re.sub(r"\D", "", v)
        if len(digits) < 8:
            raise ValueError("Phone number must include country code, e.g. 6598566543")
        return digits


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def gen_code(conn) -> str:
    for _ in range(20):
        code = "".join(random.choices(CODE_ALPHABET, k=CODE_LENGTH))
        if code.lower() in RESERVED_CODES:
            continue
        exists = conn.execute("SELECT 1 FROM links WHERE code = ?", (code,)).fetchone()
        if not exists:
            return code
    raise HTTPException(500, "Could not generate a unique code, try again")


def wa_target_url(phone: str, message: str) -> str:
    return f"https://wa.me/{phone}?text={quote(message)}"


def serialize(row: sqlite3.Row) -> dict:
    return {
        "code": row["code"],
        "label": row["label"],
        "phone": row["phone"],
        "message": row["message"],
        "clicks": row["clicks"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "short_url": f"{BASE_URL}/r/{row['code']}",
        "target_url": wa_target_url(row["phone"], row["message"]),
    }


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------
@app.post("/api/auth/signup")
def signup(payload: SignupPayload, request: Request):
    email = payload.email.lower()
    with get_db() as conn:
        existing = conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise HTTPException(409, "An account with that email already exists")
        conn.execute(
            "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
            (email, hash_password(payload.password), now_iso()),
        )
        user = conn.execute("SELECT id, email FROM users WHERE email = ?", (email,)).fetchone()

    resp = JSONResponse({"id": user["id"], "email": user["email"]})
    set_session_cookie(resp, request, user["id"])
    return resp


@app.post("/api/auth/login")
def login(payload: LoginPayload, request: Request):
    email = payload.email.lower()
    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(401, "Incorrect email or password")

    resp = JSONResponse({"id": user["id"], "email": user["email"]})
    set_session_cookie(resp, request, user["id"])
    return resp


@app.post("/api/auth/logout")
def logout():
    resp = JSONResponse({"logged_out": True})
    clear_session_cookie(resp)
    return resp


@app.get("/api/auth/me")
def me(user_id: int = Depends(get_current_user_id)):
    with get_db() as conn:
        user = conn.execute("SELECT id, email FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        raise HTTPException(401, "Session no longer valid")
    return {"id": user["id"], "email": user["email"]}


# ---------------------------------------------------------------------------
# API routes (all scoped to the logged-in user)
# ---------------------------------------------------------------------------
@app.post("/api/links")
def create_link(payload: LinkCreate, user_id: int = Depends(get_current_user_id)):
    with get_db() as conn:
        code = payload.custom_code
        if code:
            exists = conn.execute("SELECT 1 FROM links WHERE code = ?", (code,)).fetchone()
            if exists:
                raise HTTPException(409, f"Code '{code}' is already taken")
        else:
            code = gen_code(conn)

        ts = now_iso()
        conn.execute(
            "INSERT INTO links (code, user_id, label, phone, message, clicks, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
            (code, user_id, payload.label, payload.phone, payload.message, ts, ts),
        )
        row = conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
        return serialize(row)


@app.get("/api/links")
def list_links(user_id: int = Depends(get_current_user_id)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM links WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
        ).fetchall()
        return [serialize(r) for r in rows]


@app.get("/api/links/{code}")
def get_link(code: str, user_id: int = Depends(get_current_user_id)):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM links WHERE code = ? AND user_id = ?", (code, user_id)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Link not found")
        return serialize(row)


@app.put("/api/links/{code}")
def update_link(code: str, payload: LinkUpdate, user_id: int = Depends(get_current_user_id)):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM links WHERE code = ? AND user_id = ?", (code, user_id)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Link not found")

        new_phone = payload.phone if payload.phone is not None else row["phone"]
        new_message = payload.message if payload.message is not None else row["message"]
        new_label = payload.label if payload.label is not None else row["label"]

        conn.execute(
            "UPDATE links SET phone = ?, message = ?, label = ?, updated_at = ? WHERE code = ? AND user_id = ?",
            (new_phone, new_message, new_label, now_iso(), code, user_id),
        )
        row = conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
        return serialize(row)


@app.delete("/api/links/{code}")
def delete_link(code: str, user_id: int = Depends(get_current_user_id)):
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM links WHERE code = ? AND user_id = ?", (code, user_id)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Link not found")
        conn.execute("DELETE FROM links WHERE code = ? AND user_id = ?", (code, user_id))
        return {"deleted": code}


@app.get("/api/links/{code}/stats")
def link_stats(code: str, user_id: int = Depends(get_current_user_id)):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM links WHERE code = ? AND user_id = ?", (code, user_id)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Link not found")
        recent = conn.execute(
            "SELECT clicked_at FROM click_events WHERE code = ? ORDER BY clicked_at DESC LIMIT 20",
            (code,),
        ).fetchall()
        return {**serialize(row), "recent_clicks": [r["clicked_at"] for r in recent]}


# ---------------------------------------------------------------------------
# Redirect + click tracking
# ---------------------------------------------------------------------------
@app.get("/r/{code}")
def redirect_link(code: str, request: Request):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
        if not row:
            raise HTTPException(404, "Link not found")
        conn.execute("UPDATE links SET clicks = clicks + 1 WHERE code = ?", (code,))
        conn.execute(
            "INSERT INTO click_events (code, clicked_at) VALUES (?, ?)", (code, now_iso())
        )
        target = wa_target_url(row["phone"], row["message"])
        return RedirectResponse(url=target, status_code=302)


# ---------------------------------------------------------------------------
# Static dashboard
# ---------------------------------------------------------------------------
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")


@app.get("/")
def dashboard():
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"))
