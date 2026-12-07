import base64
import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import LoginFailure

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
KEY_LEN = 32
MAX_FAILED_LOGINS = 5
LOGIN_WINDOW_SECONDS = 900


def is_blocked(db: Session, key: str) -> bool:
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=LOGIN_WINDOW_SECONDS)
    count = db.scalar(select(func.count()).select_from(LoginFailure).where(LoginFailure.key == key, LoginFailure.occurred_at >= cutoff))
    return count >= MAX_FAILED_LOGINS


def record_failure(db: Session, key: str) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=LOGIN_WINDOW_SECONDS)
    db.execute(delete(LoginFailure).where(LoginFailure.occurred_at < cutoff))
    db.add(LoginFailure(key=key))
    db.commit()


def reset_failures(db: Session, key: str) -> None:
    db.execute(delete(LoginFailure).where(LoginFailure.key == key))
    db.commit()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=KEY_LEN)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt_b64, digest_b64 = stored.split("$")
        digest = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt_b64),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=KEY_LEN,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, base64.b64decode(digest_b64))


def _sign(payload: bytes) -> str:
    key = get_settings().secret_key.encode()
    return base64.urlsafe_b64encode(hmac.new(key, payload, hashlib.sha256).digest()).decode().rstrip("=")


def issue_token(user_id: str, role: str, ttl_seconds: int) -> str:
    body = json.dumps({"sub": user_id, "role": role, "iat": time.time(), "exp": int(time.time()) + ttl_seconds}, separators=(",", ":")).encode()
    encoded = base64.urlsafe_b64encode(body).decode().rstrip("=")
    return f"{encoded}.{_sign(encoded.encode())}"


def read_token(token: str) -> dict | None:
    try:
        encoded, signature = token.rsplit(".", 1)
    except ValueError:
        return None
    if not hmac.compare_digest(signature, _sign(encoded.encode())):
        return None
    padded = encoded + "=" * (-len(encoded) % 4)
    claims = json.loads(base64.urlsafe_b64decode(padded))
    if claims.get("exp", 0) < time.time():
        return None
    return claims
