"""One bounded Gemini request; no database access or publication decisions."""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from time import monotonic
from typing import Literal

from google import genai
from google.genai import errors, types
import httpx
import httpx2
from pydantic import ValidationError

from .context import BuiltTutoringContext, MAX_CONTEXT_CHARS, TutoringContextTooLarge
from .model import CandidateResponse


MODEL_ID = "gemini-3.5-flash-lite"
TIMEOUT_MS = 60_000
MAX_OUTPUT_TOKENS = 2048
TEMPERATURE = 0.7


def load_system_instruction() -> str:
    """Read the shared UTF-8 prompt independently of the working directory."""
    return (Path(__file__).parent / "prompts" / "system_prompt.txt").read_text(encoding="utf-8")

ProviderFailure = Literal[
    "configuration", "empty", "blocked", "truncated", "malformed",
    "timeout", "quota", "access", "provider_error",
]


@dataclass(frozen=True)
class TutorGeneration:
    """Schema-parsed candidate and allowlisted metadata, still subject to policy."""

    candidate: CandidateResponse
    returned_model_version: str | None
    usage: dict[str, int] | None
    latency_ms: int


class TutorProviderError(RuntimeError):
    """Safe failure metadata without provider exception bodies or partial output."""

    def __init__(
        self, code: ProviderFailure, *, returned_model_version: str | None = None,
        usage: dict[str, int] | None = None, latency_ms: int = 0,
    ):
        super().__init__(f"Tutor provider failed: {code}")
        self.code = code
        self.returned_model_version = returned_model_version
        self.usage = usage
        self.latency_ms = latency_ms


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _usage(response):
    metadata = response.usage_metadata
    if metadata is None:
        return None
    return {
        name: value for name, field in (
            ("prompt_tokens", "prompt_token_count"),
            ("output_tokens", "candidates_token_count"),
            ("thinking_tokens", "thoughts_token_count"),
            ("total_tokens", "total_token_count"),
        ) if type(value := getattr(metadata, field)) is int and value >= 0
    }


def _parse(response: types.GenerateContentResponse) -> CandidateResponse:
    """Inspect completion and parts before parsing; never trust response.parsed."""
    feedback = response.prompt_feedback
    if feedback and feedback.block_reason not in (None, "BLOCK_REASON_UNSPECIFIED"):
        raise TutorProviderError("blocked")
    candidates = response.candidates or []
    if not candidates:
        raise TutorProviderError("empty")
    if len(candidates) != 1:
        raise TutorProviderError("malformed")
    candidate = candidates[0]
    if candidate.finish_reason == "MAX_TOKENS":
        raise TutorProviderError("truncated")
    if candidate.finish_reason in (
        "SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII",
        "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT", "IMAGE_RECITATION",
    ):
        raise TutorProviderError("blocked")
    if candidate.finish_reason != "STOP":
        raise TutorProviderError("provider_error")
    content = candidate.content
    if content is None or not content.parts:
        raise TutorProviderError("empty")
    text_parts = []
    for part in content.parts:
        if part.thought:
            continue
        if set(part.model_dump(exclude_none=True)) - {"text", "thought", "thought_signature"}:
            raise TutorProviderError("malformed")
        if part.text is None:
            raise TutorProviderError("malformed")
        text_parts.append(part.text)
    text = "".join(text_parts)
    if not text.strip():
        raise TutorProviderError("empty")
    try:
        decoded = json.loads(text, object_pairs_hook=_unique_object)
        return CandidateResponse.model_validate(decoded)
    except (ValueError, ValidationError):
        raise TutorProviderError("malformed") from None


class GeminiTutor:
    """Inject this object into the future service; only generate() uses the SDK.

    Supply load_system_instruction() to both this adapter and build_context().
    """

    model_id = MODEL_ID

    def __init__(self, system_instruction: str, *, api_key: str | None = None):
        if not isinstance(system_instruction, str) or not system_instruction.strip():
            raise ValueError("system instruction must be nonblank text")
        self.system_instruction = system_instruction
        self.prompt_version = sha256(system_instruction.encode("utf-8")).hexdigest()
        self._api_key = api_key

    def _configured_key(self) -> str:
        key = self._api_key if self._api_key is not None else os.environ.get("GEMINI_API_KEY")
        if not isinstance(key, str) or not key.strip() or key.strip() == "change_me":
            raise TutorProviderError("configuration")
        return key.strip()

    def ensure_configured(self) -> None:
        """Fail before reservation if a key is absent; performs no SDK access."""
        self._configured_key()

    def generate(self, context: BuiltTutoringContext) -> TutorGeneration:
        serialized = context.serialized_context
        if len(self.system_instruction) + len(serialized) > MAX_CONTEXT_CHARS:
            raise TutoringContextTooLarge("mandatory tutoring context exceeds 24000 characters")
        key = self._configured_key()
        started = monotonic()
        response = None
        try:
            # A request-scoped client closes its transports even on failure.
            # attempts includes the initial call: 1 means zero automatic retries.
            with genai.Client(
                api_key=key.strip(), vertexai=False, enterprise=False,
                http_options=types.HttpOptions(
                    timeout=TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1),
                ),
            ) as client:
                response = client.models.generate_content(
                    model=self.model_id, contents=serialized,
                    config=types.GenerateContentConfig(
                        system_instruction=self.system_instruction,
                        temperature=TEMPERATURE, max_output_tokens=MAX_OUTPUT_TOKENS,
                        candidate_count=1, response_modalities=["TEXT"],
                        response_mime_type="application/json",
                        response_json_schema=CandidateResponse.model_json_schema(),
                        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                    ),
                )
            if monotonic() - started >= TIMEOUT_MS / 1000:
                raise TutorProviderError("timeout")
            candidate = _parse(response)
        except TutorProviderError as error:
            code = error.code
        except (TimeoutError, httpx.TimeoutException, httpx2.TimeoutException):
            code = "timeout"
        except errors.APIError as error:
            code = {408: "timeout", 504: "timeout", 429: "quota",
                    401: "access", 403: "access", 404: "access"}.get(error.code, "provider_error")
        except (errors.UnknownApiResponseError, ValidationError):
            code = "malformed"
        except Exception:
            # SDK/transport errors can embed keys, request text, and raw bodies.
            # Never return or log them, and never retry here.
            code = "provider_error"
        else:
            return TutorGeneration(
                candidate=candidate, returned_model_version=response.model_version,
                usage=_usage(response), latency_ms=max(0, int((monotonic() - started) * 1000)),
            )
        # Raise outside the except block so raw SDK exceptions are not retained
        # in __context__ on the public exception.
        raise TutorProviderError(
            code, returned_model_version=response.model_version if response else None,
            usage=_usage(response) if response else None,
            latency_ms=max(0, int((monotonic() - started) * 1000)),
        ) from None
