"""Email/password accounts with stateless signed sessions and links (DEC09)."""

import hashlib
import hmac
import logging
import re
import secrets
import time
from typing import Any

import psycopg
from psycopg.rows import dict_row

from .session import SessionEvidence, VerifiedAccount

PASSWORD_MIN = 8
PASSWORD_MAX = 128
EMAIL_MAX = 254
SESSION_SECONDS = 12 * 3600
RESET_SECONDS = 30 * 60
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
_LOGGER = logging.getLogger(__name__)


class AccountValidationError(Exception):
    """Raised when an account input fails syntactic or length validation."""


class AccountNotFound(Exception):
    """Raised when an account is not found."""


class AccountConflict(Exception):
    """Raised when an account operation conflicts with account state or business rules."""


class InvalidCredentials(Exception):
    """Raised when authentication fails due to invalid email or password."""


class UnverifiedAccount(Exception):
    """Raised when login succeeds credentials check but email is not verified."""


class InvalidLink(Exception):
    """Raised when a verification or password reset token is malformed, expired, or invalid."""


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _account(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "id": str(row["id"])}


def _now() -> int:
    return int(time.time())  # tests patch this


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    if (
        not (3 <= len(value) <= EMAIL_MAX)
        or value.count("@") != 1
        or any(c.isspace() for c in value)
    ):
        raise AccountValidationError("email is invalid")
    local_part, domain = value.split("@")
    if not local_part or not domain:
        raise AccountValidationError("email is invalid")
    return value


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8", "surrogatepass"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=32,
    )
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
        digest = hashlib.scrypt(
            password.encode("utf-8", "surrogatepass"),
            salt=salt,
            n=SCRYPT_N,
            r=SCRYPT_R,
            p=SCRYPT_P,
            dklen=32,
        )
    except ValueError:
        return False
    return hmac.compare_digest(digest, expected)


_DUMMY_HASH = hash_password("timing-equalizer")  # used when the email is unknown


# ponytail: log-only delivery; add resend/recovery request limits before wiring a real provider (DEC09 deviation 3)
def send_email(to: str, subject: str, body: str) -> None:
    _LOGGER.info("email to=%s subject=%s\n%s", to, subject, body)


class AccountService:
    def __init__(self, database_url: str, secret_key: bytes, base_url: str):
        if len(secret_key) < 32:
            raise ValueError("secret_key must be at least 32 bytes")
        self.database_url = database_url
        self.secret_key = secret_key
        self.base_url = base_url

    def _connect(self):
        return psycopg.connect(
            self.database_url, connect_timeout=5, row_factory=dict_row
        )

    def _sign(self, *parts: Any) -> str:
        return hmac.new(
            self.secret_key,
            "|".join(str(p) for p in parts).encode(),
            hashlib.sha256,
        ).hexdigest()

    def csrf_for(self, session_cookie: str) -> str:
        return self._sign("csrf", session_cookie)

    def register(self, email: str, password: str) -> None:
        email = normalize_email(email)
        if not (PASSWORD_MIN <= len(password) <= PASSWORD_MAX):
            raise AccountValidationError("password must be 8-128 characters")
        password_hash = hash_password(password)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    insert into accounts (email, password_hash)
                    values (%s, %s)
                    on conflict (email) do nothing
                    returning id
                    """,
                    (email, password_hash),
                )
                row = cur.fetchone()
        if row is not None:
            self._send_verification(row["id"], email)
        return None

    def _send_verification(self, account_id: int, email: str) -> None:
        token = f"{account_id}.{self._sign('verify', account_id, email)}"
        send_email(
            email,
            "Xác thực email MathCDT",
            f"Mở liên kết để xác thực email: {self.base_url}/auth/verify?token={token}",
        )

    def verify_email(self, token: str) -> None:
        match = re.fullmatch(r"([1-9][0-9]{0,18})\.([0-9a-f]{64})", token)
        if not match:
            raise InvalidLink("invalid verification token")
        account_id = int(match.group(1))
        signature = match.group(2)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("select email from accounts where id = %s", (account_id,))
                row = cur.fetchone()
                if row is None:
                    raise InvalidLink("account not found")
                email = row["email"]
                expected_sig = self._sign("verify", account_id, email)
                if not hmac.compare_digest(signature, expected_sig):
                    raise InvalidLink("invalid token signature")
                cur.execute(
                    "update accounts set verified_at = now() where id = %s and verified_at is null",
                    (account_id,),
                )

    def login(self, email: str, password: str) -> str:  # returns session cookie value
        try:
            normalized_email = normalize_email(email)
        except AccountValidationError:
            check_password(password, _DUMMY_HASH)
            raise InvalidCredentials("invalid credentials")

        if len(password) > PASSWORD_MAX:
            raise InvalidCredentials("invalid credentials")

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "select id, password_hash, verified_at, session_epoch from accounts where email = %s",
                    (normalized_email,),
                )
                row = cur.fetchone()

        if row is None:
            check_password(password, _DUMMY_HASH)
            raise InvalidCredentials("invalid credentials")

        if not check_password(password, row["password_hash"]):
            raise InvalidCredentials("invalid credentials")

        if row["verified_at"] is None:
            self._send_verification(row["id"], normalized_email)
            raise UnverifiedAccount("email is not verified")

        issued = _now()
        account_id = row["id"]
        epoch = row["session_epoch"]
        return f"{account_id}.{epoch}.{issued}.{self._sign('session', account_id, epoch, issued)}"

    def resolve_session(
        self, cookie: str, csrf_token: str | None, method: str
    ) -> VerifiedAccount | None:
        if not isinstance(cookie, str):
            return None
        match = re.fullmatch(
            r"([1-9][0-9]{0,18})\.([0-9]{1,10})\.([0-9]{1,12})\.([0-9a-f]{64})",
            cookie,
        )
        if not match:
            return None
        account_id = int(match.group(1))
        epoch = int(match.group(2))
        issued = int(match.group(3))
        signature = match.group(4)

        expected_sig = self._sign("session", account_id, epoch, issued)
        if not hmac.compare_digest(signature, expected_sig):
            return None

        now = _now()
        if not (issued <= now and now - issued < SESSION_SECONDS):
            return None

        if method != "GET":
            if not isinstance(csrf_token, str) or not hmac.compare_digest(
                csrf_token, self.csrf_for(cookie)
            ):
                return None

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "select session_epoch, verified_at, role from accounts where id = %s",
                    (account_id,),
                )
                row = cur.fetchone()
                if (
                    row is None
                    or row["session_epoch"] != epoch
                    or row["verified_at"] is None
                ):
                    return None
                return VerifiedAccount(account_id, row["role"])

    def account_email(self, account_id: int) -> str:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("select email from accounts where id = %s", (account_id,))
                row = cur.fetchone()
                if row is None:
                    raise InvalidCredentials("account not found")
                return row["email"]

    def logout(self, account_id: int) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "update accounts set session_epoch = session_epoch + 1 where id = %s",
                    (account_id,),
                )

    def forgot_password(self, email: str) -> None:
        try:
            normalized_email = normalize_email(email)
        except AccountValidationError:
            return

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "select id, password_hash, verified_at from accounts where email = %s",
                    (normalized_email,),
                )
                row = cur.fetchone()

        if row is not None and row["verified_at"] is not None:
            account_id = row["id"]
            password_hash = row["password_hash"]
            issued = _now()
            token = f"{account_id}.{issued}.{self._sign('reset', account_id, issued, password_hash)}"
            send_email(
                normalized_email,
                "Đặt lại mật khẩu MathCDT",
                f"Mã đặt lại mật khẩu (hiệu lực 30 phút): {token}",
            )

    def reset_password(self, token: str, new_password: str) -> None:
        if not (PASSWORD_MIN <= len(new_password) <= PASSWORD_MAX):
            raise AccountValidationError("password must be 8-128 characters")

        match = re.fullmatch(
            r"([1-9][0-9]{0,18})\.([0-9]{1,12})\.([0-9a-f]{64})", token
        )
        if not match:
            raise InvalidLink("invalid reset token")

        account_id = int(match.group(1))
        issued = int(match.group(2))
        signature = match.group(3)

        now = _now()
        if not (issued <= now and now - issued < RESET_SECONDS):
            raise InvalidLink("expired or invalid reset token")

        new_password_hash = hash_password(new_password)

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "select email, password_hash from accounts where id = %s",
                    (account_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise InvalidLink("account not found")

                email = row["email"]
                current_hash = row["password_hash"]
                expected_sig = self._sign("reset", account_id, issued, current_hash)
                if not hmac.compare_digest(signature, expected_sig):
                    raise InvalidLink("invalid reset token signature")

                cur.execute(
                    """
                    update accounts
                    set password_hash = %s, session_epoch = session_epoch + 1
                    where id = %s and password_hash = %s
                    returning id
                    """,
                    (new_password_hash, account_id, current_hash),
                )
                updated_row = cur.fetchone()
                if updated_row is None:
                    raise InvalidLink("concurrent replay lost")

        send_email(
            email,
            "Mật khẩu MathCDT đã thay đổi",
            "Mật khẩu tài khoản của bạn vừa được đặt lại. Nếu không phải bạn, hãy đặt lại mật khẩu ngay.",
        )

    def list_accounts(
        self,
        role: str | None = None,
        q: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        clauses = []
        params: list[Any] = []
        if role is not None:
            clauses.append("role = %s")
            params.append(role)
        if q is not None and q != "":
            clauses.append("email ilike %s escape '\\'")
            params.append(f"%{_escape_like(q)}%")

        where_sql = f"where {' and '.join(clauses)}" if clauses else ""

        with self._connect() as conn:
            with conn.cursor() as cur:
                count_query = f"select count(*) from accounts {where_sql}"
                cur.execute(count_query, params)
                total = cur.fetchone()["count"]

                data_query = (
                    f"select id, email, role, (verified_at is not null) as verified, created_at "
                    f"from accounts {where_sql} "
                    f"order by id "
                    f"limit %s offset %s"
                )
                cur.execute(data_query, (*params, limit, offset))
                rows = cur.fetchall()
                items = [_account(r) for r in rows]
                return items, total

    def get_account(self, account_id: int) -> dict[str, Any]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "select id, email, role, (verified_at is not null) as verified, created_at "
                    "from accounts where id = %s",
                    (account_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise AccountNotFound("Account not found")
                return _account(row)

    def set_role(self, account_id: int, role: str) -> dict[str, Any]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "select id, email, role, (verified_at is not null) as verified, created_at "
                    "from accounts where id = %s for update",
                    (account_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise AccountNotFound("Account not found")
                if row["role"] == "admin":
                    raise AccountConflict("Cannot change role of admin account")
                if row["role"] == role:
                    return _account(row)
                cur.execute(
                    """
                    update accounts
                    set role = %s, session_epoch = session_epoch + 1
                    where id = %s
                    returning id, email, role, (verified_at is not null) as verified, created_at
                    """,
                    (role, account_id),
                )
                updated = cur.fetchone()
                return _account(updated)

    def delete_account(self, actor_id: int, account_id: int) -> None:
        if actor_id == account_id:
            raise AccountConflict("Cannot delete own account")
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "select id, role from accounts where id = %s for update",
                    (account_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise AccountNotFound("Account not found")
                if row["role"] == "admin":
                    raise AccountConflict("Cannot delete admin account")
                cur.execute("delete from accounts where id = %s", (account_id,))


class SignedSessionResolver:
    """VerifiedSessionResolver backed by AccountService signed cookies."""

    def __init__(self, service: AccountService):
        self.service = service

    def resolve(self, evidence: SessionEvidence) -> VerifiedAccount | None:
        return self.service.resolve_session(
            evidence.session_token, evidence.csrf_token, evidence.method
        )
