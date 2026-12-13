from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import logging
import secrets
import smtplib
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import PasswordResetToken, StudentProfile, User
from ..schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserAccountUpdate,
    UserLogin,
    UserOut,
    UserRegister,
)
from ..security import create_access_token, hash_password, rate_limit, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger("careermate.auth")

RESET_TOKEN_TTL_MINUTES = 15


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _send_reset_email(recipient_email: str, raw_token: str) -> bool:
    """Send password reset code via SMTP if configured; returns True when dispatched."""
    settings = get_settings()
    if not settings.smtp_host:
        return False
    msg = EmailMessage()
    msg["Subject"] = f"{settings.app_name} — Password Reset Code"
    msg["From"] = settings.smtp_from_email or settings.smtp_username or "no-reply@careermate.local"
    msg["To"] = recipient_email
    msg.set_content(
        f"Use this password reset code within {RESET_TOKEN_TTL_MINUTES} minutes:\n\n"
        f"{raw_token}\n\n"
        "If you did not request a password reset, you can safely ignore this message."
    )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        server.starttls()
        if settings.smtp_username and settings.smtp_password:
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(msg)
    return True


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_register", max_requests=25, window_seconds=60))],
)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    email_lower = payload.email.lower()
    existing = db.query(User).filter(User.email == email_lower).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    settings = get_settings()
    admin_set = {e.strip().lower() for e in (settings.admin_emails or "").split(",") if e.strip()}
    assigned_role = "admin" if email_lower in admin_set else "student"

    user = User(
        email=email_lower,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=assigned_role,
    )
    db.add(user)
    db.flush()

    profile = StudentProfile(
        user_id=user.id,
        target_role="Full Stack Developer",
        target_roles_json=["Full Stack Developer"],
        current_skills_json=[],
    )
    db.add(profile)
    db.commit()
    db.refresh(user)
    return user


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("auth_login", max_requests=30, window_seconds=60))],
)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token)


@router.post(
    "/forgot-password",
    dependencies=[Depends(rate_limit("auth_forgot_password", max_requests=5, window_seconds=300))],
)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    email_lower = payload.email.lower()
    user = db.query(User).filter(User.email == email_lower).first()
    settings = get_settings()
    response_payload = {
        "message": "If an account with that email exists, a password reset code has been issued.",
        "expires_in_minutes": RESET_TOKEN_TTL_MINUTES,
    }
    if not user:
        return response_payload

    # Invalidate prior unused reset tokens for this user
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used == False,
    ).update({"used": True})

    raw_token = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    reset_row = PasswordResetToken(
        user_id=user.id,
        token_hash=_hash_reset_token(raw_token),
        expires_at=now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES),
        used=False,
    )
    db.add(reset_row)
    db.commit()

    sent_via_email = False
    if settings.smtp_host:
        try:
            sent_via_email = _send_reset_email(user.email, raw_token)
        except Exception as exc:
            logger.warning("Failed to send reset email for user_id=%s: %s", user.id, exc)

    is_local_backend = settings.backend_url.startswith("http://localhost") or settings.backend_url.startswith("http://127.0.0.1")
    if not sent_via_email and settings.dev_mode_reset_preview and is_local_backend:
        logger.info("Local dev password reset token generated for %s", user.email)
        response_payload["dev_reset_token"] = raw_token

    return response_payload


@router.post(
    "/reset-password",
    dependencies=[Depends(rate_limit("auth_reset_password", max_requests=10, window_seconds=300))],
)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    token_hash = _hash_reset_token(payload.token.strip())
    reset_row = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash, PasswordResetToken.used == False)
        .first()
    )
    if not reset_row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset code.")

    expires_at = reset_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        reset_row.used = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset code has expired. Please request a new one.")

    user = db.query(User).filter(User.id == reset_row.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.hashed_password = hash_password(payload.new_password)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used == False,
    ).update({"used": True})
    db.commit()
    return {"message": "Password updated successfully. You can now sign in with your new password."}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserOut)
def update_account(
    payload: UserAccountUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.full_name = payload.full_name.strip()
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New password must differ from current password.")
    current_user.hashed_password = hash_password(payload.new_password)
    db.commit()
    return {"message": "Password changed successfully."}
