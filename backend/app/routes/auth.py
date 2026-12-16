from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.config import get_settings
from app.database.session import get_db
from app.models.entities import User
from app.schemas.auth import TokenResponse, UserLogin, UserOut, UserRegister
from app.security.audit import record_audit_event
from app.security.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.utils.policy_helpers import get_or_create_global_policy

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    existing = (
        db.query(User)
        .filter((User.username == payload.username) | (User.email == payload.email))
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with that username or email already exists.",
        )

    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="user",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    get_or_create_global_policy(db, user.id)

    record_audit_event(
        db,
        user_id=user.id,
        action="USER_REGISTERED",
        status="success",
        details=f"Registered account '{user.username}' with role '{user.role}'.",
    )

    settings = get_settings()
    token = create_access_token(user.id, user.username, user.role)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.jwt_expire_minutes,
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = (
        db.query(User)
        .filter(
            (User.username == payload.username_or_email)
            | (User.email == payload.username_or_email)
        )
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        record_audit_event(
            db,
            user_id=user.id if user else None,
            action="USER_LOGIN_FAILED",
            status="denied",
            details="Invalid credentials submitted during login.",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    record_audit_event(
        db,
        user_id=user.id,
        action="USER_LOGIN",
        status="success",
        details=f"User '{user.username}' authenticated via JWT.",
    )
    settings = get_settings()
    token = create_access_token(user.id, user.username, user.role)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.jwt_expire_minutes,
        user=UserOut.model_validate(user),
    )


@router.post("/logout")
def logout(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record_audit_event(
        db,
        user_id=current_user.id,
        action="USER_LOGOUT",
        status="success",
        details=f"User '{current_user.username}' logged out.",
    )
    return {"status": "logged_out"}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)
