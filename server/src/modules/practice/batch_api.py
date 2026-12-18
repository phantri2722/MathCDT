"""Staff routes for planning, generating, refining and publishing AI assignments."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Header, HTTPException, Request
from fastapi.routing import APIRoute

from server.src.api_contract import SESSION_ERRORS, STORAGE_ERROR, ValidationResponse, error_response
from server.src.modules.accounts import SessionEvidence
from server.src.modules.mathematics import StackTechnicalError

from .api import AssignmentResponse, _assignment_response
from .batch_authoring import BatchAuthoringService
from .batch_model import GenerateBatchRequest, GenerateBatchResponse, PlanBatchRequest, PlanBatchResponse, PublishBatchRequest
from .batch_refine_model import MAX_REFINE_BODY_BYTES, RefineBatchRequest, RefineBatchResponse

SessionCookie = Annotated[str | None, Cookie(alias="mathcdt_session")]
CsrfHeader = Annotated[str | None, Header(alias="X-CSRF-Token")]


def _session(token: str | None, csrf: str | None) -> SessionEvidence:
    if token is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return SessionEvidence(token, csrf, "POST")


class RefineRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def limited(request: Request):
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_REFINE_BODY_BYTES:
                    raise HTTPException(status_code=413, detail="Nội dung điều chỉnh quá dài.")
                body.extend(chunk)

            async def receive():
                return {"type": "http.request", "body": bytes(body)}

            return await handler(Request(request.scope, receive))

        return limited


def build_batch_router(service: BatchAuthoringService, alias_key: bytes) -> APIRouter:
    router = APIRouter(tags=["practice"], responses={
        **SESSION_ERRORS,
        422: error_response("Request or batch spec is invalid.", ValidationResponse),
        503: STORAGE_ERROR,
    })

    @router.post("/exercises/ai-plan-batch", response_model=PlanBatchResponse)
    def ai_plan_batch(
        request: PlanBatchRequest, session_token: SessionCookie = None, csrf_token: CsrfHeader = None,
    ) -> PlanBatchResponse:
        return service.plan(_session(session_token, csrf_token), request)

    @router.post("/exercises/ai-generate-batch", response_model=GenerateBatchResponse)
    def ai_generate_batch(
        request: GenerateBatchRequest, session_token: SessionCookie = None, csrf_token: CsrfHeader = None,
    ) -> GenerateBatchResponse:
        return service.generate(_session(session_token, csrf_token), request)

    @router.post("/assignments/batch", response_model=list[AssignmentResponse], status_code=201, responses={
        409: error_response("The batch key is already in use for a different batch."),
        503: error_response("Practice storage or STACK is temporarily unavailable."),
    })
    def publish_assignment_batch(
        request: PublishBatchRequest, session_token: SessionCookie = None, csrf_token: CsrfHeader = None,
    ) -> list[AssignmentResponse]:
        """Publish the selected rows atomically and reuse the batch key for retries."""
        try:
            assignments = service.publish(_session(session_token, csrf_token), request)
        except StackTechnicalError as error:
            raise HTTPException(status_code=503, detail="STACK tạm thời không phản hồi.") from error
        return [_assignment_response(assignment) for assignment in assignments]

    refine_router = APIRouter(route_class=RefineRoute)

    @refine_router.post("/exercises/ai-refine-batch", response_model=RefineBatchResponse, responses={
        413: error_response("Refine request exceeds 64 KiB."),
        429: error_response("Authoring provider is busy or rate limited."),
        502: error_response("Authoring provider did not return a valid interpretation."),
        504: error_response("Authoring provider timed out."),
    })
    def ai_refine_batch(
        request: RefineBatchRequest, session_token: SessionCookie = None, csrf_token: CsrfHeader = None,
    ) -> RefineBatchResponse:
        return service.refine(_session(session_token, csrf_token), request, alias_key=alias_key)

    router.include_router(refine_router)
    return router
