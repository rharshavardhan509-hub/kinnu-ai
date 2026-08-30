from __future__ import annotations
import secrets, time
from collections import defaultdict, deque
from pathlib import Path
from fastapi import Request, HTTPException
from .config import settings

_hits: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(request: Request):
    # Local-only by default. Still rate-limit endpoints to reduce accidental abuse.
    now = time.time()
    key = request.client.host if request.client else "local"
    q = _hits[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.rate_limit_per_minute:
        raise HTTPException(status_code=429, detail="Too many requests; try again shortly.")
    q.append(now)


def ensure_secret_file() -> None:
    path = Path("./data/.kinnu_secret")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return
    path.write_text(secrets.token_urlsafe(64), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    # Do not print the secret.
