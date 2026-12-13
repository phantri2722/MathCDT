"""HTTP routes for registration, verification, login, logout and recovery."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Header, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from server.src.api_contract import (
    SESSION_ERRORS, STORAGE_ERROR, MessageResponse, ValidationResponse, error_response,
)

from .service import AccountService
from .session import SessionEvidence, VerifiedSessionResolver

SESSION_COOKIE = "mathcdt_session"


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CredentialsRequest(RequestModel):
    email: Annotated[str, Field(max_length=254)]
    password: Annotated[str, Field(max_length=128)]


class ForgotRequest(RequestModel):
    email: Annotated[str, Field(max_length=254)]


class ResetRequest(RequestModel):
    token: Annotated[str, Field(max_length=512)]
    new_password: Annotated[str, Field(max_length=128)]


class LoginResponse(BaseModel):
    csrf_token: str


class SessionResponse(LoginResponse):
    account_id: str
    email: str


SESSION_COOKIE_HEADER = {"Set-Cookie": {"schema": {"type": "string"}}}
INVALID_LINK = error_response("Verification or reset token is invalid or expired.")
INVALID_ACCOUNT = error_response("Account fields failed validation.", ValidationResponse)


def build_accounts_router(
    service: AccountService, session_resolver: VerifiedSessionResolver
) -> APIRouter:
    router = APIRouter(prefix="/auth", tags=["accounts"], responses={503: STORAGE_ERROR})

    @router.post("/register", status_code=202, response_model=MessageResponse,
                 responses={422: INVALID_ACCOUNT})
    def register(request: CredentialsRequest):
        service.register(request.email, request.password)
        return {
            "detail": "Nếu email hợp lệ và chưa được đăng ký, hãy kiểm tra hộp thư để xác thực tài khoản."
        }

    @router.get("/verify", response_model=MessageResponse, responses={400: INVALID_LINK})
    def verify(token: Annotated[str, Query(max_length=512)]):
        service.verify_email(token)
        return {"detail": "Email đã được xác thực. Hãy đăng nhập."}

    @router.post("/login", response_model=LoginResponse, responses={
        200: {"description": "Verified session created.", "headers": SESSION_COOKIE_HEADER},
        401: error_response("Email or password is invalid."),
        403: error_response("Email verification is required."),
    })
    def login(request: CredentialsRequest, response: Response):
        cookie = service.login(request.email, request.password)
        response.set_cookie(
            key=SESSION_COOKIE,
            value=cookie,
            httponly=True,
            secure=True,
            samesite="lax",
            path="/",
        )
        return {"csrf_token": service.csrf_for(cookie)}

    @router.get("/me", response_model=SessionResponse, responses=SESSION_ERRORS)
    def me(
        cookie: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
    ):
        if cookie is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        account = session_resolver.resolve(SessionEvidence(cookie, None, "GET"))
        if account is None:
            raise HTTPException(status_code=403, detail="Verified session required")
        return {
            "account_id": str(account.id),
            "email": service.account_email(account.id),
            "csrf_token": service.csrf_for(cookie),
        }

    @router.post("/logout", status_code=204, responses={
        **SESSION_ERRORS,
        204: {"description": "Sessions revoked and cookie cleared.", "headers": SESSION_COOKIE_HEADER},
    })
    def logout(
        cookie: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> Response:
        if cookie is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        account = session_resolver.resolve(
            SessionEvidence(cookie, csrf_token, "POST")
        )
        if account is None:
            raise HTTPException(status_code=403, detail="Verified session required")
        service.logout(account.id)
        response = Response(status_code=204)
        response.delete_cookie(
            SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax"
        )
        return response

    @router.post("/forgot", status_code=202, response_model=MessageResponse)
    def forgot(request: ForgotRequest):
        service.forgot_password(request.email)
        return {
            "detail": "Nếu email đã được xác thực, hướng dẫn đặt lại mật khẩu sẽ được gửi tới hộp thư."
        }

    @router.post("/reset", status_code=204, responses={400: INVALID_LINK, 422: INVALID_ACCOUNT})
    def reset(request: ResetRequest) -> Response:
        service.reset_password(request.token, request.new_password)
        return Response(status_code=204)

    return router
