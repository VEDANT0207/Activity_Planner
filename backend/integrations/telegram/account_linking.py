"""
Secure Telegram Account Linking Service (Phase 1)
-------------------------------------------------
- Cryptographically random single-use link tokens stored as SHA-256 hashes.
- Short TTL (10 minutes default); prior unused tokens are invalidated on new request.
- Binds strictly to Telegram's immutable numeric user_id (1-to-1 active lock).
- Never exposes passwords, emails, or cross-user metadata.
"""

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, Tuple
from sqlalchemy.orm import Session

from models import User, TelegramAccount, TelegramLinkToken


def hash_link_token(raw_token: str) -> str:
    """Computes SHA-256 hex digest of a raw linking token."""
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


def generate_link_token(db: Session, user_id: int, ttl_minutes: int = 10) -> dict:
    """
    Generates a cryptographically random, single-use linking token for an
    authenticated SmartDay user. Invalidates any previously unused tokens for this user.
    """
    now = datetime.utcnow()
    db.query(TelegramLinkToken).filter(
        TelegramLinkToken.user_id == user_id,
        TelegramLinkToken.used_at.is_(None)
    ).update({"used_at": now}, synchronize_session=False)

    raw_token = f"SD-{secrets.token_urlsafe(12)}"
    token_hash = hash_link_token(raw_token)
    expires_at = now + timedelta(minutes=ttl_minutes)

    row = TelegramLinkToken(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=expires_at,
        created_at=now
    )
    db.add(row)
    db.commit()

    return {
        "token": raw_token,
        "expires_at": expires_at.isoformat() + "Z",
        "ttl_minutes": ttl_minutes,
    }


def get_telegram_status(db: Session, user: User) -> dict:
    """Returns active Telegram link status and notification preferences for the user."""
    acct = db.query(TelegramAccount).filter(TelegramAccount.user_id == user.id).first()
    linked = bool(acct and acct.is_active)
    return {
        "linked": linked,
        "telegram_user_id": acct.telegram_user_id if linked else None,
        "telegram_username": acct.telegram_username if linked else None,
        "telegram_first_name": acct.telegram_first_name if linked else None,
        "linked_at": acct.linked_at.isoformat() + "Z" if (linked and acct.linked_at) else None,
        "notifications": {
            "daily_digest_enabled": bool(getattr(user, "daily_digest_enabled", True)),
            "daily_digest_time": getattr(user, "daily_digest_time", "07:00") or "07:00",
            "quiet_hours_start": getattr(user, "quiet_hours_start", "23:00"),
            "quiet_hours_end": getattr(user, "quiet_hours_end", "06:30"),
            "timezone": getattr(user, "timezone", "Asia/Kolkata") or "Asia/Kolkata",
        },
    }


def unlink_telegram_account(db: Session, user_id: int) -> bool:
    """Deactivates an active Telegram link and invalidates any pending link tokens."""
    now = datetime.utcnow()
    db.query(TelegramLinkToken).filter(
        TelegramLinkToken.user_id == user_id,
        TelegramLinkToken.used_at.is_(None)
    ).update({"used_at": now}, synchronize_session=False)

    acct = db.query(TelegramAccount).filter(
        TelegramAccount.user_id == user_id,
        TelegramAccount.is_active == True
    ).first()
    if not acct:
        db.commit()
        return False

    acct.is_active = False
    acct.unlinked_at = now
    db.commit()
    return True


def resolve_user_by_telegram_id(db: Session, telegram_user_id: int) -> Optional[User]:
    """Resolves an authenticated SmartDay User from an immutable Telegram numeric user_id."""
    acct = db.query(TelegramAccount).filter(
        TelegramAccount.telegram_user_id == telegram_user_id,
        TelegramAccount.is_active == True
    ).first()
    if not acct:
        return None
    return db.query(User).filter(User.id == acct.user_id).first()


def consume_link_token_for_telegram(
    db: Session,
    raw_token: str,
    telegram_user_id: int,
    telegram_username: Optional[str] = None,
    telegram_first_name: Optional[str] = None,
) -> Tuple[bool, str, Optional[User]]:
    """
    Validates a single-use link token sent from Telegram and binds the immutable
    telegram_user_id to the token's owning SmartDay user.
    Enforces strict 1-to-1 isolation without revealing other users' information.
    """
    cleaned = (raw_token or "").strip()
    if cleaned.lower().startswith("/link"):
        cleaned = cleaned[5:].strip()
    if not cleaned:
        return False, "Please provide your linking token, e.g. /link SD-...", None

    token_hash = hash_link_token(cleaned)
    now = datetime.utcnow()
    token_row = db.query(TelegramLinkToken).filter(
        TelegramLinkToken.token_hash == token_hash
    ).first()

    if not token_row:
        return False, "Invalid linking token. Please generate a fresh token from SmartDay.", None
    if token_row.used_at is not None:
        return False, "This linking token has already been used.", None
    if token_row.expires_at < now:
        return False, "This linking token has expired. Please generate a new one in SmartDay.", None

    # Enforce 1-to-1 isolation: block linking if this Telegram user already belongs to another active user
    existing_by_tg = db.query(TelegramAccount).filter(
        TelegramAccount.telegram_user_id == telegram_user_id
    ).first()
    if existing_by_tg and existing_by_tg.is_active and existing_by_tg.user_id != token_row.user_id:
        return (
            False,
            "This Telegram account is already linked to another SmartDay account. Unlink it there first.",
            None,
        )

    # Block silent overwrite if the SmartDay user already has a *different* active Telegram linked
    existing_by_user = db.query(TelegramAccount).filter(
        TelegramAccount.user_id == token_row.user_id
    ).first()
    if existing_by_user and existing_by_user.is_active and existing_by_user.telegram_user_id != telegram_user_id:
        return (
            False,
            "That SmartDay account already has another Telegram account linked. Unlink it in Settings first.",
            None,
        )

    # Clean up stale inactive row holding this telegram_user_id (from an earlier unlinked user)
    if existing_by_tg and not existing_by_tg.is_active and existing_by_tg.user_id != token_row.user_id:
        db.delete(existing_by_tg)
        db.flush()

    if existing_by_user:
        existing_by_user.telegram_user_id = telegram_user_id
        existing_by_user.telegram_username = (telegram_username or "")[:100] or None
        existing_by_user.telegram_first_name = (telegram_first_name or "")[:100] or None
        existing_by_user.is_active = True
        existing_by_user.linked_at = now
        existing_by_user.unlinked_at = None
    else:
        db.add(TelegramAccount(
            user_id=token_row.user_id,
            telegram_user_id=telegram_user_id,
            telegram_username=(telegram_username or "")[:100] or None,
            telegram_first_name=(telegram_first_name or "")[:100] or None,
            is_active=True,
            linked_at=now,
            unlinked_at=None,
        ))

    token_row.used_at = now
    user = db.query(User).filter(User.id == token_row.user_id).first()
    db.commit()
    return True, "Your Telegram account is now securely linked to SmartDay.", user
