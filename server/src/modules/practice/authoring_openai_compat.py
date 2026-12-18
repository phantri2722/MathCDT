"""Bounded OpenAI-compatible structured-output adapter for teacher exercise authoring."""

from __future__ import annotations

import base64
from collections.abc import Sequence
import json
import os
from time import monotonic
from typing import TYPE_CHECKING

import httpx
from pydantic import BaseModel, ValidationError

from .authoring_ai import (
    CLASSIFY_TEMPERATURE,
    GENERATE_TEMPERATURE,
    MAX_OUTPUT_TOKENS,
    REFINE_MAX_OUTPUT_TOKENS,
    TIMEOUT_MS,
    AuthoringAIError,
    ClassifiedExerciseCandidate,
    GeneratedExerciseCandidate,
    _CLASSIFY_SYSTEM_INSTRUCTION,
    _GENERATE_SYSTEM_INSTRUCTION,
    _REFINE_SYSTEM_INSTRUCTION,
    _build_classify_user_content,
    _build_generate_user_content,
    _decode_model,
    _refine_json_schema,
)
from .model import SkillSummary

if TYPE_CHECKING:
    from .batch_refine_model import BatchInterpretation

DEFAULT_BASE_URL = "http://127.0.0.1:1338"
# Chat proxies sometimes answer in prose; repeat the format requirement next to the task.
JSON_ONLY_SUFFIX = "\n\nChỉ trả về MỘT đối tượng JSON thuần theo schema, không giải thích, không markdown."
DEFAULT_MODEL_ID = "auto"


def _strip_json_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            header = lines[0].strip()[3:].strip().lower()
            if header in ("", "json"):
                return "\n".join(lines[1:-1]).strip()
    return stripped


def _parse_chat_completion[T: BaseModel](response: httpx.Response, model_cls: type[T]) -> T:
    if response.status_code >= 400:
        code = {
            408: "timeout",
            504: "timeout",
            429: "quota",
            401: "access",
            403: "access",
            404: "access",
        }.get(response.status_code, "provider_error")
        raise AuthoringAIError(code)

    try:
        data = response.json()
    except ValueError:
        raise AuthoringAIError("malformed") from None
    if not isinstance(data, dict) or "choices" not in data:
        raise AuthoringAIError("malformed")

    choices = data["choices"]
    if choices is None or choices == []:
        raise AuthoringAIError("empty")
    if not isinstance(choices, list) or len(choices) != 1:
        raise AuthoringAIError("malformed")

    choice = choices[0]
    if not isinstance(choice, dict):
        raise AuthoringAIError("malformed")

    finish_reason = choice.get("finish_reason")
    if finish_reason == "length":
        raise AuthoringAIError("truncated")
    if finish_reason == "content_filter":
        raise AuthoringAIError("blocked")
    if finish_reason not in (None, "stop"):
        raise AuthoringAIError("provider_error")

    message = choice.get("message")
    if not isinstance(message, dict):
        raise AuthoringAIError("malformed")

    refusal = message.get("refusal")
    if isinstance(refusal, str) and refusal.strip():
        raise AuthoringAIError("blocked")

    content = message.get("content")
    if content is None:
        raise AuthoringAIError("empty")
    if not isinstance(content, str):
        raise AuthoringAIError("malformed")
    if not content.strip():
        raise AuthoringAIError("empty")

    return _decode_model(_strip_json_fence(content), model_cls)


class OpenAICompatAuthoringProvider:
    """OpenAI-compatible chat-completions provider for teacher exercise authoring."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        model_id: str | None = None,
        api_key: str | None = None,
        basic_user: str | None = None,
        basic_password: str | None = None,
        transport: httpx.BaseTransport | None = None,
        client: httpx.Client | None = None,
    ):
        self._base_url = base_url
        self._model_id = model_id
        self._api_key = api_key
        self._basic_user = basic_user
        self._basic_password = basic_password
        self._transport = transport
        self._client = client

    def _resolve_base_url(self) -> str:
        if self._base_url is not None:
            raw = self._base_url.strip()
        elif "OPENAI_COMPAT_BASE_URL" in os.environ:
            raw = os.environ["OPENAI_COMPAT_BASE_URL"].strip()
        else:
            raw = DEFAULT_BASE_URL
        cleaned = raw.rstrip("/").removesuffix("/v1")  # the path below adds /v1 itself
        if not cleaned:
            raise AuthoringAIError("configuration")
        return cleaned

    def _resolve_model_id(self) -> str:
        if self._model_id is not None:
            raw = self._model_id.strip()
        elif "OPENAI_COMPAT_MODEL" in os.environ:
            raw = os.environ["OPENAI_COMPAT_MODEL"].strip()
        else:
            raw = DEFAULT_MODEL_ID
        if not raw:
            raise AuthoringAIError("configuration")
        return raw

    def _auth_headers(self) -> dict[str, str]:
        api_key = self._api_key if self._api_key is not None else os.environ.get("OPENAI_COMPAT_API_KEY")
        if isinstance(api_key, str) and api_key.strip():
            return {"Authorization": f"Bearer {api_key.strip()}"}

        basic_user = self._basic_user if self._basic_user is not None else os.environ.get("OPENAI_COMPAT_BASIC_USER")
        basic_password = (
            self._basic_password
            if self._basic_password is not None
            else os.environ.get("OPENAI_COMPAT_BASIC_PASSWORD")
        )
        if isinstance(basic_user, str) and basic_user.strip() and isinstance(basic_password, str):
            token = base64.b64encode(f"{basic_user.strip()}:{basic_password}".encode("utf-8")).decode("ascii")
            return {"Authorization": f"Basic {token}"}

        return {}

    def _call_structured[T: BaseModel](
        self,
        *,
        system_instruction: str,
        user_content: str,
        model_cls: type[T],
        temperature: float,
        response_schema: dict | None = None,
        max_output_tokens: int = MAX_OUTPUT_TOKENS,
    ) -> T:
        base_url = self._resolve_base_url()
        model_id = self._resolve_model_id()
        headers = self._auth_headers()
        schema = response_schema or model_cls.model_json_schema()
        system_message = f"{system_instruction}\n\nJSON schema:\n{json.dumps(schema, ensure_ascii=False)}"
        payload = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": system_message},
                {"role": "user", "content": user_content + JSON_ONLY_SUFFIX},
            ],
            "temperature": temperature,
            "max_tokens": max_output_tokens,
        }
        # Some proxies answer in free text when response_format is set; OPENAI_COMPAT_JSON_MODE=0 turns it off.
        if os.environ.get("OPENAI_COMPAT_JSON_MODE", "1").strip() != "0":
            payload["response_format"] = {"type": "json_object"}
        url = f"{base_url}/v1/chat/completions"

        started = monotonic()
        try:
            if self._client is not None:
                response = self._client.post(url, json=payload, headers=headers)
            else:
                with httpx.Client(timeout=TIMEOUT_MS / 1000, transport=self._transport) as client:
                    response = client.post(url, json=payload, headers=headers)
            if monotonic() - started >= TIMEOUT_MS / 1000:
                raise AuthoringAIError("timeout")
            return _parse_chat_completion(response, model_cls)
        except AuthoringAIError as error:
            code = error.code
        except (TimeoutError, httpx.TimeoutException):
            code = "timeout"
        except ValidationError:
            code = "malformed"
        except Exception:
            code = "provider_error"
        raise AuthoringAIError(
            code,
            latency_ms=max(0, int((monotonic() - started) * 1000)),
        ) from None

    def generate_exercise(
        self,
        prompt: str,
        skills: Sequence[SkillSummary],
        *,
        feedback: str | None = None,
    ) -> GeneratedExerciseCandidate:
        return self._call_structured(
            system_instruction=_GENERATE_SYSTEM_INSTRUCTION,
            user_content=_build_generate_user_content(prompt, skills, feedback=feedback),
            model_cls=GeneratedExerciseCandidate,
            temperature=GENERATE_TEMPERATURE,
        )

    def interpret_batch_refine(self, prompt: str) -> BatchInterpretation:
        from .batch_refine_model import BatchInterpretation

        return self._call_structured(
            system_instruction=_REFINE_SYSTEM_INSTRUCTION,
            user_content=prompt,
            model_cls=BatchInterpretation,
            temperature=CLASSIFY_TEMPERATURE,
            response_schema=_refine_json_schema(BatchInterpretation.model_json_schema()),
            max_output_tokens=REFINE_MAX_OUTPUT_TOKENS,
        )

    def classify_exercise(
        self,
        equation_text: str,
        statement: str | None,
        skills: Sequence[SkillSummary],
    ) -> ClassifiedExerciseCandidate:
        return self._call_structured(
            system_instruction=_CLASSIFY_SYSTEM_INSTRUCTION,
            user_content=_build_classify_user_content(equation_text, statement, skills),
            model_cls=ClassifiedExerciseCandidate,
            temperature=CLASSIFY_TEMPERATURE,
        )
