import threading
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt
from fastapi import Request, HTTPException, Depends, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.models import User


# In-memory revoked token JTI store for single-worker deployments.
# For multi-worker production deployments, back this with Redis.
_revoked_jtis: dict[str, float] = {}
_revocation_lock = threading.Lock()


def _prune_revoked_tokens(now_ts: float) -> None:
    expired = [jti for jti, exp_ts in _revoked_jtis.items() if exp_ts <= now_ts]
    for jti in expired:
        del _revoked_jtis[jti]


def revoke_token(token: str) -> None:
    """Revoke a JWT access token by recording its JTI until expiry."""
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.algorithm],
            options={"verify_exp": False},
        )
    except JWTError:
        return
    jti = payload.get("jti")
    exp = payload.get("exp")
    if not jti:
        return
    now_ts = datetime.now(timezone.utc).timestamp()
    exp_ts = float(exp) if isinstance(exp, (int, float)) else now_ts + settings.access_token_expire_minutes * 60
    with _revocation_lock:
        _prune_revoked_tokens(now_ts)
        _revoked_jtis[str(jti)] = exp_ts


def is_token_revoked(jti: str | None) -> bool:
    if not jti:
        return False
    now_ts = datetime.now(timezone.utc).timestamp()
    with _revocation_lock:
        _prune_revoked_tokens(now_ts)
        return str(jti) in _revoked_jtis


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except ValueError:
        return False


def create_access_token(
    subject: str | int,
    expires_delta: timedelta | None = None,
    **extra_claims,
) -> str:
    """Create a JWT access token with unique jti and explicit token type."""
    now = datetime.now(timezone.utc)
    exp = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))

    to_encode = {
        "iat": now,
        "exp": exp,
        "sub": str(subject),
        "jti": uuid.uuid4().hex,
        "type": "access",
    }
    to_encode.update(extra_claims)

    encoded = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded


def decode_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except JWTError as e:
        raise JWTError(f"Token validation failed: {e}") from e
    token_type = payload.get("type")
    if token_type is not None and token_type != "access":
        raise JWTError("Invalid token type")
    if is_token_revoked(payload.get("jti")):
        raise JWTError("Token has been revoked")
    return payload


def get_token_from_header(authorization: str | None) -> str | None:
    """Extract Bearer token from Authorization header."""
    if not authorization:
        return None
    parts = authorization.split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1]
    return None


async def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    """Dependency: get the current authenticated user from JWT token in Authorization header.

    Returns the User object if authenticated, raises HTTPException otherwise.
    """
    authorization: str | None = request.headers.get("Authorization")
    token = get_token_from_header(authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_token(token)
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    username: str | None = payload.get("sub")
    if username is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is disabled",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def require_role(
    allowed_roles: list[str],
):
    """Dependency factory: require one of the allowed roles.

    Usage: Depends(require_role(["admin", "agent"]))
    """

    def dependency(
        current_user: User = Depends(get_current_user),
    ) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return dependency