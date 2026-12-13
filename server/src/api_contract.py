"""Shared response schemas and OpenAPI security metadata."""

from fastapi import FastAPI
from pydantic import BaseModel


class MessageResponse(BaseModel):
    detail: str


class ValidationIssue(BaseModel):
    loc: list[str | int]
    msg: str
    type: str


class ValidationResponse(BaseModel):
    detail: str | list[ValidationIssue]


def error_response(description: str, model=MessageResponse) -> dict:
    return {"model": model, "description": description}


SESSION_ERRORS = {
    401: error_response("Session cookie is missing."),
    403: error_response("Session is invalid, or a write lacks a valid CSRF token."),
}
STORAGE_ERROR = error_response("Database is temporarily unavailable.")


def describe_session_security(app: FastAPI) -> None:
    """Describe cookie and CSRF together without changing runtime validation."""
    default_openapi = app.openapi

    def openapi():
        if app.openapi_schema is not None:
            return app.openapi_schema

        schema = default_openapi()
        schema["components"]["securitySchemes"] = {
            "SessionCookie": {
                "type": "apiKey",
                "in": "cookie",
                "name": "mathcdt_session",
                "description": "Verified session cookie issued by login.",
            },
            "CsrfToken": {
                "type": "apiKey",
                "in": "header",
                "name": "X-CSRF-Token",
                "description": "CSRF token returned by login or the session endpoint.",
            },
        }
        security_parameters = {
            ("cookie", "mathcdt_session"): "SessionCookie",
            ("header", "X-CSRF-Token"): "CsrfToken",
        }
        for operations in schema["paths"].values():
            for operation in operations.values():
                parameters = operation.pop("parameters", [])
                security = {}
                remaining = []
                for parameter in parameters:
                    scheme = security_parameters.get((parameter["in"], parameter["name"]))
                    if scheme:
                        security[scheme] = []
                    else:
                        remaining.append(parameter)
                if security:
                    operation["security"] = [security]
                if remaining:
                    operation["parameters"] = remaining
                elif security and "requestBody" not in operation:
                    operation["responses"].pop("422", None)
        return schema

    app.openapi = openapi
