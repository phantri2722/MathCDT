
from fastapi import APIRouter, status

from modules.accounts.schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserResponse,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/accounts", tags=["Accounts"])


@router.post(
    "/register",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(payload: RegisterRequest):
    return {"detail": "Registration endpoint - not implemented"}


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest):
    return {
        "access_token": "placeholder",
        "token_type": "bearer",
        "user": {
            "id": "00000000-0000-0000-0000-000000000001",
            "email": payload.email,
            "display_name": "Placeholder User",
            "is_email_verified": False,
        },
    }


@router.post("/refresh", response_model=AuthResponse)
def refresh(payload: RefreshRequest):
    return {
        "access_token": "placeholder",
        "token_type": "bearer",
        "user": {
            "id": "00000000-0000-0000-0000-000000000001",
            "email": "placeholder@example.com",
            "display_name": "Placeholder User",
            "is_email_verified": False,
        },
    }


@router.post("/logout", response_model=MessageResponse)
def logout(payload: LogoutRequest):
    return {"detail": "Logout endpoint - not implemented"}


@router.get("/me", response_model=UserResponse)
def get_me():
    return {
        "id": "00000000-0000-0000-0000-000000000001",
        "email": "placeholder@example.com",
        "display_name": "Placeholder User",
        "is_email_verified": False,
    }


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
)
def forgot_password(payload: ForgotPasswordRequest):
    return {"detail": "Password recovery endpoint - not implemented"}


@router.post(
    "/reset-password",
    response_model=MessageResponse,
)
def reset_password(payload: ResetPasswordRequest):
    return {"detail": "Password reset endpoint - not implemented"}


@router.post(
    "/verify-email",
    response_model=MessageResponse,
)
def verify_email(payload: VerifyEmailRequest):
    return {"detail": "Email verification endpoint - not implemented"}
