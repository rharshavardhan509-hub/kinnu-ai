from datetime import datetime, timedelta, timezone
from typing import Annotated
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from .config import settings, effective_secret_key
from .database import connect

password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def create_user(username: str, password: str) -> int:
    hashed = password_hash.hash(password)
    with connect() as db:
        cur = db.execute("INSERT INTO users(username,password_hash) VALUES (?,?)", (username, hashed))
        uid = int(cur.lastrowid)
        db.execute("INSERT INTO user_settings(user_id) VALUES (?)", (uid,))
        return uid


def authenticate(username: str, password: str):
    with connect() as db:
        row = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if not row or not password_hash.verify(password, row["password_hash"]):
        return None
    return row


def make_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=settings.token_expire_minutes)},
        effective_secret_key(),
        algorithm="HS256",
    )


def current_user(token: Annotated[str, Depends(oauth2_scheme)]):
    try:
        payload = jwt.decode(token, effective_secret_key(), algorithms=["HS256"])
        uid = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    with connect() as db:
        row = db.execute("SELECT id,username FROM users WHERE id=?", (uid,)).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return row
