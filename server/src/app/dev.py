"""Local server entrypoint: uv run uvicorn server.src.app.dev:app."""

from contextlib import suppress
import logging
import os
from pathlib import Path

from server.src.app.main import create_app


def _setting(name: str, default: str | None = None) -> str:
    if name in os.environ:
        return os.environ[name]
    env_path = Path(__file__).resolve().parents[3] / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            key, sep, val = line.partition("=")
            if sep and key.strip() == name:
                return val.strip()
    if default is not None:
        return default
    raise RuntimeError(f"{name} is required")


logging.basicConfig(level=logging.INFO)

# Optional: without a key, tutoring answers 503 and everything else still works.
with suppress(RuntimeError):
    os.environ["GEMINI_API_KEY"] = _setting("GEMINI_API_KEY")
with suppress(RuntimeError):
    os.environ["GEMINI_EMBEDDING_MODEL"] = _setting("GEMINI_EMBEDDING_MODEL")
with suppress(RuntimeError):
    os.environ["GEMINI_AUTHORING_MODEL"] = _setting("GEMINI_AUTHORING_MODEL")
for _name in (
    "AUTHORING_PROVIDER",
    "OPENAI_COMPAT_BASE_URL",
    "OPENAI_COMPAT_MODEL",
    "OPENAI_COMPAT_API_KEY",
    "OPENAI_COMPAT_BASIC_USER",
    "OPENAI_COMPAT_BASIC_PASSWORD",
    "OPENAI_COMPAT_JSON_MODE",
    "OPENAI_COMPAT_TIMEOUT_SECONDS",
    "OPENAI_COMPAT_MAX_CONCURRENT_CALLS",
    "OPENAI_COMPAT_REQUEST_BUDGET_SECONDS",
):
    with suppress(RuntimeError):
        os.environ[_name] = _setting(_name)

# Optional: without STACK_API_URL, stack_v1 checks report check_failed.
with suppress(RuntimeError):
    os.environ["STACK_API_URL"] = _setting("STACK_API_URL")
with suppress(RuntimeError):
    os.environ["STACK_MAX_CONCURRENCY"] = _setting("STACK_MAX_CONCURRENCY")
app = create_app(
    _setting("DATABASE_URL"),
    _setting("SECRET_KEY").encode(),
    base_url=os.environ.get("MATHCDT_BASE_URL", "http://127.0.0.1:8000"),
    adaptation_recommendations=_setting("ADAPTATION_RECOMMENDATIONS", "baseline"),
    adaptation_tutoring=_setting("ADAPTATION_TUTORING", "off"),
)
