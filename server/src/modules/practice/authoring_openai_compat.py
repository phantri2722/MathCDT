"""Bounded OpenAI-compatible structured-output adapter for teacher exercise authoring."""

from __future__ import annotations

import base64
from collections.abc import Sequence
import json
import math
import os
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import TYPE_CHECKING

import httpx
from pydantic import BaseModel, ValidationError

from .authoring_ai import (
    CLASSIFY_TEMPERATURE,
    GENERATE_TEMPERATURE,
    MAX_OUTPUT_TOKENS,
    REFINE_MAX_OUTPUT_TOKENS,
    AuthoringAIError,
    ClassifiedExerciseCandidate,
    GeneratedExerciseCandidate,
    _CLASSIFY_SYSTEM_INSTRUCTION,
    _GENERATE_SYSTEM_INSTRUCTION,
    _REFINE_SYSTEM_INSTRUCTION,
    _build_classify_user_content,
    _build_generate_user_content,
    _refine_json_schema,
    _unique_object,
)
from .model import SkillSummary

if TYPE_CHECKING:
    from .batch_refine_model import BatchInterpretation

DEFAULT_BASE_URL = "http://127.0.0.1:1338"
# Chat proxies sometimes answer in free text; repeat the format requirement next to the task.
JSON_ONLY_SUFFIX = "\n\nChỉ trả về MỘT đối tượng JSON thuần theo schema, không giải thích, không markdown."
NON_JSON_RETRY_SUFFIX = (
    "\n\nLần trả lời trước không phải đối tượng JSON hợp lệ theo schema. "
    "CHỈ trả về DUY NHẤT một đối tượng JSON hợp lệ, không thêm văn bản nào khác."
)
_REFINE_COMPAT_GUIDANCE = (
    "\nVí dụ mẫu định dạng JSON bắt buộc:\n"
    '1) Hạ độ khó xuống mức 1 cho nhóm phụ thuộc trợ giảng: '
    '{"operations":[{"op":"regenerate","selector":{"type":"segment","segment":"support_dependent"},'
    '"difficulty_mode":"set","difficulty_value":1,"hint":"Mức 1 cơ bản"}]}\n'
    '2) Bỏ nhóm Giỏi (advanced) ra khỏi bài hiện tại, tạo riêng 3 bài độ khó 3: '
    '{"operations":[{"op":"remove","selector":{"type":"segment","segment":"advanced"}},'
    '{"op":"add","selector":{"type":"segment","segment":"advanced"},"count":3,'
    '"difficulty_mode":"set","difficulty_value":3,"hint":"Độ khó 3"}]}\n'
    "Lưu ý: Không dùng trường target_difficulty hay difficulty_delta; luôn dùng difficulty_mode và difficulty_value."
)
DEFAULT_MODEL_ID = "auto"
DEFAULT_TIMEOUT_SECONDS = 90.0
DEFAULT_MAX_CONCURRENT_CALLS = 1
DEFAULT_REQUEST_BUDGET_SECONDS = 360.0


def _extract_first_json_object(text: str) -> dict:
    decoder = json.JSONDecoder(object_pairs_hook=_unique_object)
    pos = text.find("{")
    while pos != -1:
        try:
            decoded, _ = decoder.raw_decode(text, pos)
        except json.JSONDecodeError:
            pos = text.find("{", pos + 1)
            continue
        except (ValueError, RecursionError):
            raise AuthoringAIError("malformed") from None
        if isinstance(decoded, dict):
            return decoded
        pos = text.find("{", pos + 1)
    raise AuthoringAIError("malformed")


def _decode_first_json_model[T: BaseModel](text: str, model_cls: type[T]) -> T:
    decoded = _extract_first_json_object(text)
    try:
        return model_cls.model_validate(decoded)
    except (ValueError, ValidationError, RecursionError):
        raise AuthoringAIError("malformed") from None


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

    return _decode_first_json_model(content, model_cls)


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
        timeout_seconds: float | None = None,
        max_concurrent_calls: int | None = None,
        request_budget_seconds: float | None = None,
        transport: httpx.BaseTransport | None = None,
        client: httpx.Client | None = None,
    ):
        self._base_url = base_url
        self._model_id = model_id
        self._api_key = api_key
        self._basic_user = basic_user
        self._basic_password = basic_password
        self._timeout_seconds = timeout_seconds
        self._max_concurrent_calls = max_concurrent_calls
        self._request_budget_seconds = request_budget_seconds
        self._transport = transport
        self._client = client
        self._slots_lock = Lock()
        self._slots_limit: int | None = None
        self._slots: BoundedSemaphore | None = None

    @property
    def timeout_seconds(self) -> float:
        if self._timeout_seconds is not None:
            value = float(self._timeout_seconds)
        elif "OPENAI_COMPAT_TIMEOUT_SECONDS" in os.environ:
            raw = os.environ["OPENAI_COMPAT_TIMEOUT_SECONDS"].strip()
            try:
                value = float(raw)
            except ValueError:
                raise AuthoringAIError("configuration") from None
        else:
            value = DEFAULT_TIMEOUT_SECONDS
        if not math.isfinite(value) or value <= 0:
            raise AuthoringAIError("configuration")
        return value

    @property
    def max_concurrent_calls(self) -> int:
        if self._max_concurrent_calls is not None:
            value = int(self._max_concurrent_calls)
        elif "OPENAI_COMPAT_MAX_CONCURRENT_CALLS" in os.environ:
            raw = os.environ["OPENAI_COMPAT_MAX_CONCURRENT_CALLS"].strip()
            try:
                value = int(raw)
            except ValueError:
                raise AuthoringAIError("configuration") from None
        else:
            value = DEFAULT_MAX_CONCURRENT_CALLS
        if value < 1:
            raise AuthoringAIError("configuration")
        return value

    @property
    def request_budget_seconds(self) -> float:
        if self._request_budget_seconds is not None:
            value = float(self._request_budget_seconds)
        elif "OPENAI_COMPAT_REQUEST_BUDGET_SECONDS" in os.environ:
            raw = os.environ["OPENAI_COMPAT_REQUEST_BUDGET_SECONDS"].strip()
            try:
                value = float(raw)
            except ValueError:
                raise AuthoringAIError("configuration") from None
        else:
            value = DEFAULT_REQUEST_BUDGET_SECONDS
        if not math.isfinite(value) or value < 0:
            raise AuthoringAIError("configuration")
        return value

    @property
    def authoring_slots(self) -> BoundedSemaphore:
        limit = self.max_concurrent_calls
        with self._slots_lock:
            if self._slots is None or self._slots_limit != limit:
                self._slots = BoundedSemaphore(limit)
                self._slots_limit = limit
            return self._slots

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
        timeout_seconds = self.timeout_seconds
        headers = self._auth_headers()
        schema = response_schema or model_cls.model_json_schema()
        schema_json = json.dumps(schema, ensure_ascii=False)
        system_message = f"{system_instruction}\n\nJSON schema:\n{schema_json}"
        # Some OpenAI-compat proxies drop role="system"; keep instructions and schema in user too.
        user_base = f"{user_content}\n\n{system_message}"
        json_mode = os.environ.get("OPENAI_COMPAT_JSON_MODE", "1").strip() != "0"
        url = f"{base_url}/v1/chat/completions"

        started = monotonic()
        for attempt in range(2):
            suffix = JSON_ONLY_SUFFIX if attempt == 0 else NON_JSON_RETRY_SUFFIX
            payload = {
                "model": model_id,
                "messages": [
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": user_base + suffix},
                ],
                "temperature": temperature,
                "max_tokens": max_output_tokens,
            }
            # Some proxies answer in free text when response_format is set; OPENAI_COMPAT_JSON_MODE=0 turns it off.
            if json_mode:
                payload["response_format"] = {"type": "json_object"}

            attempt_started = monotonic()
            try:
                if self._client is not None:
                    response = self._client.post(url, json=payload, headers=headers)
                else:
                    with httpx.Client(timeout=timeout_seconds, transport=self._transport) as client:
                        response = client.post(url, json=payload, headers=headers)
                if monotonic() - attempt_started >= timeout_seconds:
                    raise AuthoringAIError("timeout")
                return _parse_chat_completion(response, model_cls)
            except AuthoringAIError as error:
                code = error.code
                if code == "malformed" and attempt == 0:
                    continue
            except (TimeoutError, httpx.TimeoutException):
                code = "timeout"
            except ValidationError:
                code = "malformed"
                if attempt == 0:
                    continue
            except Exception:
                code = "provider_error"
            break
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
        from .batch_refine_model import BatchInterpretation, WireBatchInterpretation

        wire = self._call_structured(
            system_instruction=_REFINE_SYSTEM_INSTRUCTION + _REFINE_COMPAT_GUIDANCE,
            user_content=prompt,
            model_cls=WireBatchInterpretation,
            temperature=CLASSIFY_TEMPERATURE,
            response_schema=_refine_json_schema(BatchInterpretation.model_json_schema()),
            max_output_tokens=REFINE_MAX_OUTPUT_TOKENS,
        )
        try:
            return wire.to_batch_interpretation()
        except (ValueError, ValidationError, RecursionError):
            raise AuthoringAIError("malformed") from None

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
