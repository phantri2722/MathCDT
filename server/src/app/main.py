"""FastAPI application wiring for MathCDT."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import psycopg

from server.src.modules.accounts import VerifiedSessionResolver
from server.src.modules.practice import (
    PracticeConflict,
    PracticeNotFound,
    PracticeRepository,
    PracticeService,
    PracticeValidationError,
)
from server.src.modules.practice.api import build_practice_router
from server.src.modules.tutoring import (
    GeminiTutor, TutoringAccessDenied, TutoringConflict, TutoringContextTooLarge,
    TutoringFailure, TutoringNotFound, TutoringRepository, TutoringService,
    build_tutoring_router, load_system_instruction, tutoring_exception_handler,
)


def create_app(
    database_url: str, session_resolver: VerifiedSessionResolver, *,
    tutor_provider: GeminiTutor | None = None,
) -> FastAPI:
    app = FastAPI(title="MathCDT API")
    service = PracticeService(PracticeRepository(database_url))
    app.include_router(build_practice_router(service, session_resolver))
    provider = tutor_provider if tutor_provider is not None else GeminiTutor(load_system_instruction())
    tutor_service = TutoringService(TutoringRepository(database_url), provider)
    app.include_router(build_tutoring_router(tutor_service, session_resolver))
    for error_type in (TutoringAccessDenied, TutoringNotFound, TutoringConflict, TutoringContextTooLarge, TutoringFailure):
        app.add_exception_handler(error_type, tutoring_exception_handler)

    @app.middleware("http")
    async def prevent_private_caching(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith(("/attempts", "/exercises", "/practice/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(PracticeNotFound)
    async def practice_not_found(_request: Request, _error: PracticeNotFound):
        return JSONResponse(status_code=404, content={"detail": "Practice resource not found"})

    @app.exception_handler(PracticeConflict)
    async def practice_conflict(_request: Request, error: PracticeConflict):
        return JSONResponse(status_code=409, content={"detail": str(error)})

    @app.exception_handler(PracticeValidationError)
    async def practice_validation(_request: Request, error: PracticeValidationError):
        return JSONResponse(status_code=422, content={"detail": str(error)})

    @app.exception_handler(psycopg.Error)
    async def database_failure(request: Request, _error: psycopg.Error):
        if "/tutoring/exchanges" in request.url.path:
            return await tutoring_exception_handler(request, TutoringFailure("storage_unavailable"))
        return JSONResponse(
            status_code=503,
            content={"detail": "Practice storage is temporarily unavailable"},
        )

    return app
