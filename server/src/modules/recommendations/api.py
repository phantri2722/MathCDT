"""Authenticated HTTP route for the next-exercise recommendation."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException
from pydantic import BaseModel

from server.src.api_contract import SESSION_ERRORS, STORAGE_ERROR
from server.src.modules.accounts import SessionEvidence, VerifiedSessionResolver
from server.src.modules.practice.model import Exercise

from .service import Recommendation, RecommendationService


class ExerciseResponse(BaseModel):
    id: str
    exercise_key: str
    equation_text: str


class RecommendationResponse(BaseModel):
    exercise: ExerciseResponse | None
    reason_code: str
    explanation: str


def build_recommendation_router(
    service: RecommendationService, session_resolver: VerifiedSessionResolver
) -> APIRouter:
    router = APIRouter(tags=["recommendations"], responses={**SESSION_ERRORS, 503: STORAGE_ERROR})

    def read_account(
        session_token: Annotated[
            str | None, Cookie(alias="mathcdt_session")
        ] = None,
    ) -> int:
        if session_token is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        account = session_resolver.resolve(SessionEvidence(session_token, None, "GET"))
        if account is None or account.id < 1:
            raise HTTPException(status_code=403, detail="Verified session required")
        return account.id

    @router.get("/recommendations", response_model=RecommendationResponse)
    def get_recommendation(
        owner_id: Annotated[int, Depends(read_account)],
    ) -> RecommendationResponse:
        recommendation = service.recommend(owner_id)
        return _response(recommendation)

    return router


def _response(recommendation: Recommendation) -> RecommendationResponse:
    exercise = recommendation.exercise
    return RecommendationResponse(
        exercise=_exercise_response(exercise) if exercise is not None else None,
        reason_code=recommendation.reason_code,
        explanation=recommendation.explanation,
    )


def _exercise_response(exercise: Exercise) -> ExerciseResponse:
    return ExerciseResponse(
        id=str(exercise.id),
        exercise_key=exercise.exercise_key,
        equation_text=exercise.equation_text,
    )
