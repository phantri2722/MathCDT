from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post("/register", response_model=RegisterResponse)
def register(request: RegisterRequest) -> RegisterResponse:
    return {"detail": "Registration endpoint - not implemented"}


@router.post("/login", response_model=LoginResponse)
def login(request: LoginRequest) -> LoginResponse:
    return {"detail": "Login endpoint - not implemented"}


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(request: ForgotPasswordRequest) -> MessageResponse:
    return {"detail": "Password recovery endpoint - not implemented"}


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(request: ResetPasswordRequest) -> MessageResponse:
    return {"detail": "Resetpassword endpoint - not implemented"}
