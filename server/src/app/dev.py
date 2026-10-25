"""Local development entrypoint with a stand-in session resolver."""

import os
from pathlib import Path

from server.src.app.main import create_app
from server.src.modules.accounts import SessionEvidence, VerifiedAccount


# ponytail: fixed dev session, delete when the real accounts module (F01/F03) lands
class DevSessionResolver:
    def resolve(self, evidence: SessionEvidence) -> VerifiedAccount | None:
        if evidence.session_token != "dev":
            return None
        if evidence.method != "GET" and evidence.csrf_token != "dev":
            return None
        return VerifiedAccount(int(os.environ.get("MATHCDT_DEV_ACCOUNT_ID", "1")))


def _database_url() -> str:
    if "DATABASE_URL" in os.environ:
        return os.environ["DATABASE_URL"]
    env_path = Path(__file__).resolve().parents[3] / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            key, sep, val = line.partition("=")
            if sep and key.strip() == "DATABASE_URL":
                return val.strip()
    raise RuntimeError("DATABASE_URL is required")


if os.environ.get("MATHCDT_DEV_AUTH") != "1":
    raise RuntimeError("server.src.app.dev requires MATHCDT_DEV_AUTH=1")

app = create_app(_database_url(), DevSessionResolver())
