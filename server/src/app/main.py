"""FastAPI application wiring for MathCDT."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import psycopg

from server.src.api_contract import describe_session_security
from server.src.modules.adaptation.repository import AdaptationRepository
from server.src.modules.accounts import (
    AccountConflict,
    AccountNotFound,
    AccountService,
    AccountValidationError,
    InvalidCredentials,
    InvalidLink,
    SignedSessionResolver,
    UnverifiedAccount,
    VerifiedSessionResolver,
    build_account_management_router,
    build_accounts_router,
)
from server.src.modules.practice import (
    AuthoringAIError,
    ExerciseAuthoringProvider,
    PracticeConflict,
    PracticeForbidden,
    PracticeNotFound,
    PracticeRepository,
    PracticeService,
    PracticeValidationError,
)
from server.src.modules.practice.api import build_practice_router
from server.src.modules.practice.batch_api import build_batch_router
from server.src.modules.practice.batch_authoring import BatchAuthoringService
from server.src.modules.practice.learner_digest import LearnerDigestService
from server.src.modules.recommendations.api import build_recommendation_router
from server.src.modules.recommendations.embedding_store import EmbeddingStore
from server.src.modules.recommendations.service import RecommendationService
from server.src.modules.tutoring import (
    GeminiTutor, TutoringAccessDenied, TutoringConflict, TutoringContextTooLarge,
    TutoringFailure, TutoringNotFound, TutoringRepository, TutoringService,
    build_tutoring_router, load_system_instruction, tutoring_exception_handler,
)

API_V1_PREFIX = "/api/v1"


def create_app(
    database_url: str,
    secret_key: bytes,
    session_resolver: VerifiedSessionResolver | None = None,
    base_url: str = "http://127.0.0.1:8000",
    *,
    tutor_provider: GeminiTutor | None = None,
    authoring_provider: ExerciseAuthoringProvider | None = None,
    adaptation_recommendations: str = "baseline",
    adaptation_tutoring: str = "off",
) -> FastAPI:
    if adaptation_tutoring not in ("off", "on"):
        raise ValueError("Invalid tutoring adaptation configuration")
    app = FastAPI(title="MathCDT API", version="1.0.0")
    accounts = AccountService(database_url, secret_key, base_url)
    resolver = session_resolver or SignedSessionResolver(accounts)
    service = PracticeService(
        PracticeRepository(database_url),
        authoring_provider=authoring_provider,
    )
    adaptation = AdaptationRepository(database_url)
    embeddings = EmbeddingStore(database_url)
    provider = tutor_provider if tutor_provider is not None else GeminiTutor(load_system_instruction())
    tutor_service = TutoringService(
        TutoringRepository(database_url), provider, adaptation_enabled=adaptation_tutoring == "on",
    )
    for error_type in (TutoringAccessDenied, TutoringNotFound, TutoringConflict, TutoringContextTooLarge, TutoringFailure):
        app.add_exception_handler(error_type, tutoring_exception_handler)
    for router in (
        build_accounts_router(accounts, resolver),
        build_account_management_router(accounts, resolver),
        build_practice_router(service, resolver),
        build_batch_router(
            BatchAuthoringService(service, LearnerDigestService(adaptation, resolver), embeddings), secret_key,
        ),
        build_recommendation_router(
            RecommendationService(
                service, adaptation, mode=adaptation_recommendations, embeddings=embeddings,
            ), resolver,
        ),
        build_tutoring_router(tutor_service, resolver),
    ):
        app.include_router(router, prefix=API_V1_PREFIX)
        app.include_router(router, include_in_schema=False)
    describe_session_security(app)

    @app.middleware("http")
    async def prevent_private_caching(request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path.startswith((f"{API_V1_PREFIX}/", "/attempts", "/exercises", "/practice/", "/auth", "/recommendations", "/accounts", "/assignments", "/skills")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(AccountValidationError)
    async def account_validation(_request: Request, error: AccountValidationError):
        return JSONResponse(status_code=422, content={"detail": str(error)})

    @app.exception_handler(AccountNotFound)
    async def account_not_found(_request: Request, _error: AccountNotFound):
        return JSONResponse(status_code=404, content={"detail": "Account not found"})

    @app.exception_handler(AccountConflict)
    async def account_conflict(_request: Request, error: AccountConflict):
        return JSONResponse(status_code=409, content={"detail": str(error)})

    @app.exception_handler(PracticeForbidden)
    async def practice_forbidden(_request: Request, _error: PracticeForbidden):
        return JSONResponse(status_code=403, content={"detail": "Role not permitted"})

    @app.exception_handler(InvalidCredentials)
    async def invalid_credentials(_request: Request, _error: InvalidCredentials):
        return JSONResponse(
            status_code=401,
            content={"detail": "Email hoặc mật khẩu không đúng."},
        )

    @app.exception_handler(UnverifiedAccount)
    async def unverified_account(_request: Request, _error: UnverifiedAccount):
        return JSONResponse(
            status_code=403,
            content={
                "detail": "Email chưa được xác thực. Liên kết xác thực mới đã được gửi."
            },
        )

    @app.exception_handler(InvalidLink)
    async def invalid_link(_request: Request, _error: InvalidLink):
        return JSONResponse(
            status_code=400,
            content={
                "detail": "Liên kết không hợp lệ hoặc đã hết hạn. Hãy yêu cầu liên kết mới."
            },
        )

    @app.exception_handler(PracticeNotFound)
    async def practice_not_found(_request: Request, _error: PracticeNotFound):
        return JSONResponse(status_code=404, content={"detail": "Practice resource not found"})

    @app.exception_handler(PracticeConflict)
    async def practice_conflict(_request: Request, error: PracticeConflict):
        return JSONResponse(status_code=409, content={"detail": str(error)})

    @app.exception_handler(PracticeValidationError)
    async def practice_validation(_request: Request, error: PracticeValidationError):
        return JSONResponse(status_code=422, content={"detail": str(error)})

    @app.exception_handler(AuthoringAIError)
    async def authoring_ai_failure(_request: Request, error: AuthoringAIError):
        mapping = {
            "configuration": (503, "Chưa cấu hình khóa AI (GEMINI_API_KEY) trên máy chủ."),
            "quota": (429, "Dịch vụ AI đang quá tải hoặc hết hạn mức. Vui lòng thử lại sau."),
            "timeout": (504, "Trợ lý AI phản hồi quá lâu. Vui lòng thử lại."),
            "blocked": (422, "Yêu cầu bị bộ lọc an toàn AI từ chối. Hãy diễn đạt lại rõ ràng hơn."),
        }
        status_code, detail = mapping.get(
            error.code,
            (502, "Trợ lý AI chưa thể xử lý yêu cầu lúc này. Vui lòng thử lại."),
        )
        return JSONResponse(status_code=status_code, content={"detail": detail})

    @app.exception_handler(psycopg.Error)
    async def database_failure(request: Request, _error: psycopg.Error):
        if "/tutoring/exchanges" in request.url.path:
            return await tutoring_exception_handler(request, TutoringFailure("storage_unavailable"))
        return JSONResponse(
            status_code=503,
            content={"detail": "Practice storage is temporarily unavailable"},
        )

    return app
