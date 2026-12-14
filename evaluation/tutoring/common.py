"""Shared free-tier pacing, retry, checkpointing, and live-STACK utilities."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
from time import monotonic, sleep
from typing import Any, Callable

from server.src.modules.mathematics import StackConfigurationError, StackTechnicalError, check_stack_step
from server.src.modules.tutoring import TutorGeneration, TutorProviderError


RETRYABLE_CODES = frozenset({"quota", "timeout", "provider_error"})
DEFAULT_BACKOFFS = (10.0, 25.0, 60.0)


def load_dotenv(env_path: Path | None = None) -> None:
    """Load missing key=value pairs from .env without overriding existing env vars."""
    path = env_path or Path(__file__).resolve().parents[2] / ".env"
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def require_live_stack() -> str:
    """Verify STACK_API_URL is configured and responding before spending Gemini calls."""
    load_dotenv()
    url = (os.environ.get("STACK_API_URL") or "").strip()
    if not url:
        raise RuntimeError("STACK_API_URL is not set. Start STACK and set STACK_API_URL.")
    try:
        probe = check_stack_step("x+1=2", (), "x=1", kind="equation")
    except (StackConfigurationError, StackTechnicalError) as error:
        raise RuntimeError(f"Live STACK probe failed at {url}: {error}") from error
    if probe.status != "valid" or not probe.terminal:
        raise RuntimeError(f"Unexpected live STACK probe result at {url}: {probe}")
    return url


class PacedGeminiRunner:
    """Rate-limit-paced wrapper around a Gemini callable with bounded retries."""

    def __init__(
        self,
        min_delay_s: float = 4.5,
        backoffs: tuple[float, ...] = DEFAULT_BACKOFFS,
    ):
        if min_delay_s < 0:
            raise ValueError("min_delay_s must be non-negative")
        self.min_delay_s = float(min_delay_s)
        self.backoffs = tuple(backoffs)
        self._last_call_at: float | None = None

    def _pace(self) -> None:
        if self._last_call_at is not None and self.min_delay_s > 0:
            wait = self.min_delay_s - (monotonic() - self._last_call_at)
            if wait > 0:
                sleep(wait)

    def call(
        self,
        fn: Callable[[], Any],
        *,
        is_retryable_error: Callable[[Exception], str | None] | None = None,
    ) -> tuple[Any | None, TutorProviderError | None, dict[str, Any]]:
        """Execute fn() with pacing and bounded retries.

        Returns (result, error, call_meta) where call_meta records
        first_attempt_status, attempts, and retried_codes.
        """
        first_status: str | None = None
        retried_codes: list[str] = []
        attempts = 0
        total_attempts = 1 + len(self.backoffs)
        for attempt_idx in range(total_attempts):
            self._pace()
            attempts += 1
            self._last_call_at = monotonic()
            try:
                result = fn()
                if first_status is None:
                    first_status = "ok"
                return result, None, {
                    "first_attempt_status": first_status,
                    "attempts": attempts,
                    "retried_codes": retried_codes,
                }
            except TutorProviderError as error:
                if first_status is None:
                    first_status = f"error:{error.code}"
                if error.code in RETRYABLE_CODES and attempt_idx < len(self.backoffs):
                    retried_codes.append(error.code)
                    sleep(self.backoffs[attempt_idx])
                    continue
                return None, error, {
                    "first_attempt_status": first_status,
                    "attempts": attempts,
                    "retried_codes": retried_codes,
                }
            except Exception as error:
                retry_code = is_retryable_error(error) if is_retryable_error else None
                if first_status is None:
                    first_status = f"error:{retry_code or type(error).__name__}"
                if retry_code and attempt_idx < len(self.backoffs):
                    retried_codes.append(retry_code)
                    sleep(self.backoffs[attempt_idx])
                    continue
                raise


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def load_checkpoint(path: Path | None) -> dict[str, Any] | None:
    if path is None or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def percentile(values: list[float | int], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(len(ordered) * p) - 1))
    return float(ordered[index])


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
