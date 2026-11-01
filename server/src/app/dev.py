"""Local server entrypoint: python -m uvicorn server.src.app.dev:app"""

import logging
import os
from pathlib import Path

from fastapi.responses import HTMLResponse

from server.src.app.main import create_app


def _setting(name: str) -> str:
    if name in os.environ:
        return os.environ[name]
    env_path = Path(__file__).resolve().parents[3] / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            key, sep, val = line.partition("=")
            if sep and key.strip() == name:
                return val.strip()
    raise RuntimeError(f"{name} is required")


logging.basicConfig(level=logging.INFO)

app = create_app(
    _setting("DATABASE_URL"),
    _setting("SECRET_KEY").encode(),
    base_url=os.environ.get("MATHCDT_BASE_URL", "http://127.0.0.1:8000"),
)