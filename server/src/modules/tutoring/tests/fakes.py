"""Finite offline tutor responses for runner and future service integration tests."""

from collections import deque
from hashlib import sha256
from threading import Event, Lock

from server.src.modules.tutoring.context import BuiltTutoringContext
from server.src.modules.tutoring.model import CandidateResponse
from server.src.modules.tutoring.provider import (
    TutorGeneration, TutorProviderError, load_system_instruction,
)


def candidate_response(
    assistance_type="hint", *, root=None, equations=(), target="current",
    kind="answer", message="Offline test response.",
) -> CandidateResponse:
    """Declare exact fake content, including policy-invalid mathematics if needed."""
    return CandidateResponse.model_validate({
        "kind": kind, "assistance_type": assistance_type, "message": message,
        "worked_sequences": [] if root is None else [{
            "target": target, "root": root, "equations": list(equations),
        }],
    })


class FakeTutor:
    """Record calls and consume one explicit response/error per call; never retry.

    Optional events let a test pause generation while it edits work or revokes
    a session. Waiting is bounded so a broken concurrency test fails promptly.
    """

    model_id = "offline-fake-tutor"

    def __init__(
        self, responses, *, system_instruction=None,
        started: Event | None = None, release: Event | None = None,
        wait_timeout: float = 5,
    ):
        self.system_instruction = load_system_instruction() if system_instruction is None else system_instruction
        self.prompt_version = sha256(self.system_instruction.encode("utf-8")).hexdigest()
        self.contexts: list[BuiltTutoringContext] = []
        self._responses = deque(responses)
        self._lock = Lock()
        self.started = started
        self.release = release
        self.wait_timeout = wait_timeout

    def ensure_configured(self) -> None:
        """Fake generation needs no credentials or network configuration."""

    def generate(self, context: BuiltTutoringContext) -> TutorGeneration:
        with self._lock:
            self.contexts.append(context)
            if not self._responses:
                raise AssertionError("unexpected extra tutor call: fake responses exhausted")
            response = self._responses.popleft()
        if self.started is not None:
            self.started.set()
        if self.release is not None and not self.release.wait(timeout=self.wait_timeout):
            raise AssertionError("test did not release fake tutor generation")
        if isinstance(response, TutorProviderError):
            raise response
        return TutorGeneration(
            candidate=CandidateResponse.model_validate(response),
            returned_model_version="offline-fake", usage={
                "prompt_tokens": 10, "output_tokens": 5, "thinking_tokens": 0,
            }, latency_ms=3,
        )
