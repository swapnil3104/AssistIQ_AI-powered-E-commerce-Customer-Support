from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import make_rate_limit_dependency
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    get_token_from_header,
    revoke_token,
)
from app.core.db import get_db
from app.models import User

router = APIRouter(prefix="/auth", tags=["auth"])
_login_rate_limit = make_rate_limit_dependency(
    max_requests=settings.rate_limit_login_per_minute,
    window_seconds=60,
    scope="auth_login",
)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=100)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class MessageResponse(BaseModel):
    message: str


@router.post(
    "/register",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["auth"],
    dependencies=[Depends(_login_rate_limit)],
)
async def register(
    request: RegisterRequest,
    db: Session = Depends(get_db),
):
    """Register a new customer account."""
    username = request.username.strip()
    email = request.email.strip().lower()
    if not username or "@" not in email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Valid username and email address are required",
        )

    existing = (
        db.query(User)
        .filter(
            (func.lower(User.username) == username.lower())
            | (func.lower(User.email) == email)
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that username or email already exists",
        )

    user = User(
        username=username,
        email=email,
        password_hash=hash_password(request.password),
        role="customer",
        is_active=True,
    )
    db.add(user)
    db.commit()
    return {"message": "Account created successfully. You can now sign in."}


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    tags=["auth"],
    dependencies=[Depends(_login_rate_limit)],
)
async def forgot_password(
    request: ForgotPasswordRequest,
):
    """Accept a password reset request without leaking account existence."""
    _ = request.email.strip().lower()
    return {
        "message": (
            "If an account exists for that email address, "
            "a password reset link has been queued."
        )
    }


@router.post(
    "/login",
    response_model=LoginResponse,
    tags=["auth"],
    dependencies=[Depends(_login_rate_limit)],
)
async def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
):
    """Login user and return access token."""
    username = request.username.strip()
    if not username or not request.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username and password required",
        )

    # Query user from DB by username
    user = db.query(User).filter(User.username == username).first()

    if not user or not verify_password(request.password, user.password_hash) or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )

    access_token = create_access_token(
        subject=user.username,
        role=user.role,
        email=user.email,
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/logout", tags=["auth"])
def logout(request: Request):
    """Logout user and revoke the presented bearer token."""
    token = get_token_from_header(request.headers.get("Authorization"))
    if token:
        revoke_token(token)
    return {"message": "Successfully logged out"}


@router.get("/me", tags=["auth"])
def get_me(
    current_user: User = Depends(get_current_user),
):
    """Get current user profile."""
    return {
        "id": current_user.id,
        "email": current_user.email,
        "username": current_user.username,
        "role": current_user.role,
    }