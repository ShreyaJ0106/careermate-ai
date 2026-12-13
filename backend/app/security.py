import base64
import hashlib
import hmac
import json
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Deque, Dict, Optional

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, status
from jose import JWTError, jwt
from passlib.context import CryptContext

from .config import get_settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: int, email: str, expires_delta: Optional[timedelta] = None) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload = {"sub": str(user_id), "email": email, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[dict[str, Any]]:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except JWTError:
        return None


def _get_fernet() -> Fernet:
    """Derive a valid 32-byte urlsafe Fernet key from config."""
    settings = get_settings()
    if settings.token_encryption_key:
        raw_key = settings.token_encryption_key.encode("utf-8")
        try:
            return Fernet(raw_key)
        except Exception:
            digest = hashlib.sha256(raw_key).digest()
            return Fernet(base64.urlsafe_b64encode(digest))
    digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    """Encrypt sensitive tokens (e.g., Notion OAuth access tokens) at rest."""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> Optional[str]:
    """Decrypt stored secret; returns None if invalid/corrupted."""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None


def sign_oauth_state(user_id: int, nonce: str) -> str:
    """Create an HMAC-signed OAuth state token bound to the user."""
    settings = get_settings()
    payload = {"uid": user_id, "nonce": nonce, "iat": int(datetime.now(timezone.utc).timestamp())}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("utf-8")
    sig = hmac.new(settings.secret_key.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def verify_oauth_state(state: str, max_age_seconds: int = 600) -> Optional[dict[str, Any]]:
    """Validate signed OAuth state and return payload if valid and unexpired."""
    settings = get_settings()
    if "." not in state:
        return None
    body, sig = state.split(".", 1)
    expected = hmac.new(settings.secret_key.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body.encode("utf-8")).decode("utf-8"))
    except Exception:
        return None
    iat = payload.get("iat", 0)
    now_ts = int(datetime.now(timezone.utc).timestamp())
    if now_ts - iat > max_age_seconds:
        return None
    return payload


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter keyed by (scope, client_ip)."""

    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please wait a moment and try again.",
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def rate_limit(scope: str, max_requests: int = 30, window_seconds: int = 60):
    """FastAPI dependency enforcing sliding-window rate limiting per client IP."""

    def _dependency(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        rate_limiter.check(f"{scope}:{client_host}", max_requests=max_requests, window_seconds=window_seconds)

    return _dependency


def validate_strong_password(password: str) -> str:
    """Enforce strong password rules consistently for registration and password resets."""
    issues = []
    if len(password) < 8:
        issues.append("at least 8 characters")
    if len(password) > 128:
        issues.append("at most 128 characters")
    if any(ch.isspace() for ch in password):
        issues.append("no spaces")
    if not any(ch.isupper() for ch in password):
        issues.append("an uppercase letter (A-Z)")
    if not any(ch.islower() for ch in password):
        issues.append("a lowercase letter (a-z)")
    if not any(ch.isdigit() for ch in password):
        issues.append("a number (0-9)")
    if not any(not ch.isalnum() and not ch.isspace() for ch in password):
        issues.append("a special character (e.g. !@#$%)")
    if issues:
        raise ValueError("Password must include: " + ", ".join(issues) + ".")
    return password

