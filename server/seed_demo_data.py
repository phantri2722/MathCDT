"""Idempotent demo database seeder for MathCDT (`mathcdt_dev` only by default)."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from urllib.parse import urlparse
from uuid import NAMESPACE_DNS, UUID, uuid5

import psycopg
from psycopg.rows import dict_row

from server.demo_data import (
    ASSIGNMENTS, ATTEMPTS, DEFAULT_STUDENT, PRIMARY_TEACHER, SECONDARY_TEACHER,
    STUDENT_PROFILES, TEACHER_EXERCISES, UNVERIFIED_STUDENTS, VERIFIED_STUDENTS,
    AttemptSpec, StudentArchetype, TutorExchangeSpec,
)
from server.src.modules.accounts.service import hash_password
from server.src.modules.accounts.session import VerifiedAccount
from server.src.modules.adaptation.policy import select_support_dependent_skill
from server.src.modules.adaptation.repository import AdaptationRepository
from server.src.modules.adaptation.service import build_learner_profile
from server.src.modules.mathematics import StackTechnicalError, solve_stack_equation
from server.src.modules.practice.repository import PracticeRepository
from server.src.modules.practice.service import PracticeService
from server.src.modules.recommendations.service import PRACTICE_ORDER


REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = REPO_ROOT / ".env"
DOCS_PATH = REPO_ROOT / "docs" / "demo-accounts.md"
PROMPT_VERSION_HEX = "183de9fb7e52db3dafa7500dba2549841ba50f09a209f0d438c13c2b064cbf54"

def _load_env_setting(name: str) -> str | None:
    if value := os.environ.get(name):
        return value.strip()
    if ENV_PATH.is_file():
        for line in ENV_PATH.read_text(encoding="utf-8-sig").splitlines():
            key, sep, val = line.partition("=")
            if sep and key.strip() == name:
                return val.strip()
    return None


def _ensure_stack_env() -> str:
    stack_url = _load_env_setting("STACK_API_URL")
    if not stack_url:
        raise RuntimeError("STACK_API_URL must be set in environment or .env before running --apply.")
    os.environ["STACK_API_URL"] = stack_url
    if concurrency := _load_env_setting("STACK_MAX_CONCURRENCY"):
        os.environ.setdefault("STACK_MAX_CONCURRENCY", concurrency)
    return stack_url


def _assert_target_db(database_url: str, *, allow_any_db: bool) -> str:
    db_name = urlparse(database_url).path.lstrip("/")
    if not allow_any_db and db_name != "mathcdt_dev":
        raise RuntimeError(
            f"Refusing to seed database {db_name!r}; expected 'mathcdt_dev' (pass --allow-any-db to override)."
        )
    return db_name


def _deterministic_uuid(tag: str) -> UUID:
    return uuid5(NAMESPACE_DNS, f"mathcdt-demo:v1:{tag}")


def _check_stack_health() -> None:
    try:
        res = solve_stack_equation("x+1=2", kind="equation")
    except StackTechnicalError as error:
        raise RuntimeError(f"STACK endpoint is unreachable: {error}") from error
    if res.status == "invalid":
        raise RuntimeError(f"STACK sanity check returned unexpected status: {res}")


def _fetch_accounts(conn: psycopg.Connection) -> dict[str, dict]:
    rows = conn.execute("select id, email, role, verified_at from accounts").fetchall()
    return {row["email"]: row for row in rows}


def _fetch_exercises(conn: psycopg.Connection) -> dict[str, dict]:
    rows = conn.execute(
        "select id, exercise_key, equation_text, visibility from exercises where retired_at is null"
    ).fetchall()
    return {row["exercise_key"]: row for row in rows}


def _fetch_active_assignments(conn: psycopg.Connection) -> set[tuple[int, int]]:
    rows = conn.execute(
        "select exercise_id, student_id from exercise_assignments where revoked_at is null"
    ).fetchall()
    return {(row["exercise_id"], row["student_id"]) for row in rows}


def _fetch_attempt_keys(conn: psycopg.Connection) -> set[tuple[int, UUID]]:
    rows = conn.execute("select owner_id, client_attempt_key from practice_attempts").fetchall()
    return {(row["owner_id"], row["client_attempt_key"]) for row in rows}


def _insert_tutor_exchange_if_missing(
    conn: psycopg.Connection,
    *,
    attempt_id: int,
    client_request_key: UUID,
    selected_step_id: int,
    check_id: int,
    parent_exchange_id: int | None,
    attempt_state_version: int,
    exchange_spec: TutorExchangeSpec,
) -> tuple[int, bool]:
    existing = conn.execute(
        "select id from tutoring_exchanges where attempt_id = %s and client_request_key = %s",
        (attempt_id, client_request_key),
    ).fetchone()
    if existing is not None:
        return int(existing["id"]), False

    manifest = {
        "check_id": str(check_id),
        "earlier_steps": [],
        "selected_step_id": str(selected_step_id),
        "predecessor_step_id": None,
        "ancestor_exchange_ids": [str(parent_exchange_id)] if parent_exchange_id is not None else [],
        "omitted_exchange_count": 0,
        "path_to_selected_valid": False,
        "worked_step_root_source": "original",
        "worked_step_root_step_id": None,
        "path_to_predecessor_valid": True,
        "omitted_earlier_step_count": 0,
    }
    response = {
        "kind": "answer",
        "message": exchange_spec.message,
        "assistance_type": exchange_spec.help_level,
        "worked_sequences": [],
    }
    row = conn.execute(
        """
        insert into tutoring_exchanges (
            attempt_id, client_request_key, selected_step_id, check_id, parent_exchange_id,
            attempt_state_version, context_manifest, question, help_level, presentation,
            status, published_response, published_assistance, model_id, prompt_version,
            policy_version, latency_ms, created_at, expires_at, finished_at, published_at
        )
        values (
            %s, %s, %s, %s, %s,
            %s, %s::jsonb, %s, %s, 'standard',
            'published', %s::jsonb, %s, 'gemini-3.5-flash-lite', %s,
            'tutoring-v1', 1200, now(), now() + interval '120 seconds', now(), now()
        )
        returning id
        """,
        (
            attempt_id,
            client_request_key,
            selected_step_id,
            check_id,
            parent_exchange_id,
            attempt_state_version,
            json.dumps(manifest, ensure_ascii=False),
            exchange_spec.question,
            exchange_spec.help_level,
            json.dumps(response, ensure_ascii=False),
            exchange_spec.help_level,
            PROMPT_VERSION_HEX,
        ),
    ).fetchone()
    return int(row["id"]), True


def _backdate_attempt_timestamps(
    conn: psycopg.Connection,
    attempt_id: int,
    base_time: datetime,
    *,
    force: bool,
) -> None:
    attempt_row = conn.execute(
        "select created_at from practice_attempts where id = %s",
        (attempt_id,),
    ).fetchone()
    if attempt_row is None:
        return
    # Only backdate freshly created (or recently seeded within 2h) attempts so re-runs are idempotent.
    if not force and attempt_row["created_at"] <= datetime.now(timezone.utc) - timedelta(hours=2):
        return

    steps = conn.execute(
        "select id from practice_steps where attempt_id = %s order by id",
        (attempt_id,),
    ).fetchall()
    last_ts = base_time
    step_check_times: dict[int, datetime] = {}

    for idx, step in enumerate(steps, start=1):
        submitted_at = base_time + timedelta(seconds=idx * 90)
        conn.execute(
            "update practice_steps set submitted_at = %s where id = %s",
            (submitted_at, step["id"]),
        )
        checks = conn.execute(
            "select id from practice_checks where attempt_id = %s and step_id = %s order by id",
            (attempt_id, step["id"]),
        ).fetchall()
        for c_idx, check in enumerate(checks):
            checked_at = submitted_at + timedelta(seconds=2 + c_idx)
            conn.execute(
                "update practice_checks set checked_at = %s where id = %s",
                (checked_at, check["id"]),
            )
            conn.execute(
                "update error_observations set recorded_at = %s where check_id = %s",
                (checked_at, check["id"]),
            )
            step_check_times[check["id"]] = checked_at
            if checked_at > last_ts:
                last_ts = checked_at

    exchanges = conn.execute(
        "select id, check_id from tutoring_exchanges where attempt_id = %s order by id",
        (attempt_id,),
    ).fetchall()
    for t_idx, ex in enumerate(exchanges):
        anchor = step_check_times.get(ex["check_id"], base_time)
        created_at = anchor + timedelta(seconds=15 + t_idx * 20)
        published_at = created_at + timedelta(seconds=2)
        expires_at = created_at + timedelta(seconds=120)
        conn.execute(
            """
            update tutoring_exchanges
            set created_at = %s, finished_at = %s, published_at = %s, expires_at = %s
            where id = %s
            """,
            (created_at, published_at, published_at, expires_at, ex["id"]),
        )
        if published_at > last_ts:
            last_ts = published_at

    conn.execute(
        "update practice_attempts set created_at = %s, updated_at = %s where id = %s",
        (base_time, last_ts, attempt_id),
    )


def _seed_student_attempts(
    database_url: str,
    student_email: str,
    student_id: int,
    specs: list[AttemptSpec],
    exercises: dict[str, dict],
    existing_attempt_keys: set[tuple[int, UUID]],
    anchor_now: datetime,
) -> tuple[int, int, int]:
    practice = PracticeService(PracticeRepository(database_url))
    created_attempts = 0
    created_steps = 0
    created_exchanges = 0

    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        for spec in specs:
            if spec.exercise_key not in exercises:
                raise RuntimeError(f"Missing exercise {spec.exercise_key!r} for attempt.")
            exercise_id = exercises[spec.exercise_key]["id"]
            attempt_key = _deterministic_uuid(f"{spec.student_email}:{spec.exercise_key}:attempt")
            is_new_attempt = (student_id, attempt_key) not in existing_attempt_keys

            state = practice.create_attempt(student_id, exercise_id, attempt_key, role="student")
            if is_new_attempt:
                created_attempts += 1

            existing_steps_count = len(state.steps)
            by_step: dict[int, list[TutorExchangeSpec]] = {}
            for ex in spec.tutor_exchanges:
                by_step.setdefault(ex.after_step_idx, []).append(ex)

            parent_exchange_id: int | None = None
            tutor_counter = 0

            for idx, (position, equation_text) in enumerate(spec.steps, start=1):
                step_key = _deterministic_uuid(f"{spec.student_email}:{spec.exercise_key}:step:{idx}")
                state = practice.submit_step(
                    student_id,
                    state.id,
                    position,
                    equation_text,
                    step_key,
                    state.state_version,
                )
                for ex_spec in by_step.get(idx, ()):
                    tutor_counter += 1
                    latest_step = max(state.steps, key=lambda s: s.id)
                    latest_check = max(
                        (c for c in state.checks if c.step_id == latest_step.id),
                        key=lambda c: c.id,
                    )
                    req_key = _deterministic_uuid(
                        f"{spec.student_email}:{spec.exercise_key}:tutor:{tutor_counter}"
                    )
                    ex_id, inserted = _insert_tutor_exchange_if_missing(
                        conn,
                        attempt_id=state.id,
                        client_request_key=req_key,
                        selected_step_id=latest_step.id,
                        check_id=latest_check.id,
                        parent_exchange_id=parent_exchange_id,
                        attempt_state_version=state.state_version,
                        exchange_spec=ex_spec,
                    )
                    conn.commit()
                    parent_exchange_id = ex_id
                    if inserted:
                        created_exchanges += 1

            if len(state.steps) > existing_steps_count:
                created_steps += len(state.steps) - existing_steps_count

            failed_checks = [c for c in state.checks if c.outcome == "check_failed"]
            if failed_checks:
                raise RuntimeError(
                    f"STACK check_failed on {spec.student_email} / {spec.exercise_key}: {failed_checks}"
                )
            if state.completed != spec.expected_completed:
                raise RuntimeError(
                    f"Completion mismatch for {spec.student_email} / {spec.exercise_key}: "
                    f"expected completed={spec.expected_completed}, got {state.completed} "
                    f"(checks={[(c.outcome, c.feedback) for c in state.checks]})"
                )

            base_time = anchor_now - timedelta(days=spec.days_ago)
            _backdate_attempt_timestamps(conn, state.id, base_time, force=is_new_attempt)
            conn.commit()

    return created_attempts, created_steps, created_exchanges


def write_demo_accounts_doc(database_url: str, password: str, output_path: Path = DOCS_PATH) -> None:
    """Inspect live mathcdt_dev and write docs/demo-accounts.md with credentials and learner profiles."""
    adaptation = AdaptationRepository(database_url)
    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        accounts = conn.execute(
            """
            select id, email, role, (verified_at is not null) as verified
            from accounts
            order by id
            """
        ).fetchall()
        assign_rows = conn.execute(
            """
            select ea.student_id, ea.assigned_by, ea.due_at,
                   exists (
                       select 1 from practice_attempts pa
                       where pa.exercise_id = ea.exercise_id and pa.owner_id = ea.student_id
                         and pa.hidden_at is null and pa.completed
                   ) as completed,
                   exists (
                       select 1 from practice_attempts pa
                       where pa.exercise_id = ea.exercise_id and pa.owner_id = ea.student_id
                         and pa.hidden_at is null and not pa.completed
                   ) as in_progress
            from exercise_assignments ea
            where ea.revoked_at is null
            """
        ).fetchall()
        attempt_rows = conn.execute(
            """
            select owner_id, count(*) as total,
                   count(*) filter (where completed) as completed,
                   count(*) filter (where not completed) as in_progress,
                   max(updated_at) as last_active
            from practice_attempts
            where hidden_at is null
            group by owner_id
            """
        ).fetchall()

    now_utc = datetime.now(timezone.utc)
    assign_by_student: dict[int, list[dict]] = {}
    assign_by_teacher: dict[int, int] = {}
    for row in assign_rows:
        assign_by_student.setdefault(row["student_id"], []).append(row)
        if row["assigned_by"] is not None:
            assign_by_teacher[row["assigned_by"]] = assign_by_teacher.get(row["assigned_by"], 0) + 1
    attempts_by_owner = {row["owner_id"]: row for row in attempt_rows}

    preexisting = [a for a in accounts if a["email"] in ("admin@vnu.edu.vn", PRIMARY_TEACHER, DEFAULT_STUDENT)]
    new_teachers = [a for a in accounts if a["role"] == "teacher" and a["email"] != PRIMARY_TEACHER]
    students_by_group: dict[str, list[dict]] = {code: [] for code in ("A", "B", "C", "D", "E", "F", "G")}
    student_insights: dict[int, dict] = {}

    for acct in accounts:
        if acct["role"] != "student":
            continue
        email = acct["email"]
        sid = acct["id"]
        archetype = STUDENT_PROFILES.get(
            email,
            StudentArchetype("C", "Khác", "Tài khoản học sinh trong hệ thống."),
        )
        students_by_group.setdefault(archetype.group_code, []).append(acct)

        inputs = adaptation.load_recommendation_inputs(sid)
        profile = build_learner_profile(inputs.evidence)
        dep_decision = select_support_dependent_skill(inputs, PRACTICE_ORDER, profile=profile)

        mastered = [
            f"`{k}` ({v.positive.count}+/{v.negative.count}-)"
            for k, v in sorted(profile.mastery.items())
            if v.positive.count > 0
        ]
        errors = [
            f"{err.sources[0] and k[1]} (×{len(err.sources)})"
            for k, err in sorted(profile.errors.items())
        ]
        # Map pattern_key -> Vietnamese label from evidence checks
        label_map: dict[str, str] = {}
        for att in inputs.evidence.attempts:
            for chk in att.checks:
                if chk.error is not None:
                    label_map[chk.error.pattern_key] = chk.error.label_vi
        errors_vi = [
            f"{label_map.get(k[1], k[1])} (×{len(err.sources)})"
            for k, err in sorted(profile.errors.items())
        ]
        tutor_total = sum(s.offered.count for s in profile.support.values())
        dep_skill = dep_decision.trace.skill_key if dep_decision and dep_decision.trace else None

        s_assigns = assign_by_student.get(sid, [])
        overdue = sum(
            1 for r in s_assigns
            if not r["completed"] and r["due_at"] is not None and r["due_at"] < now_utc
        )
        att_stat = attempts_by_owner.get(sid)
        last_active_str = (
            att_stat["last_active"].astimezone(timezone(timedelta(hours=7))).strftime("%d/%m/%Y")
            if att_stat and att_stat["last_active"]
            else "—"
        )
        student_insights[sid] = {
            "archetype": archetype,
            "assign_total": len(s_assigns),
            "overdue": overdue,
            "att_total": att_stat["total"] if att_stat else 0,
            "att_done": att_stat["completed"] if att_stat else 0,
            "att_wip": att_stat["in_progress"] if att_stat else 0,
            "last_active": last_active_str,
            "mastered": mastered,
            "errors": errors_vi,
            "tutor_total": tutor_total,
            "dep_skill": dep_skill,
        }

    lines: list[str] = [
        "# Danh sách Tài khoản & Hồ sơ Học sinh Demo (`mathcdt_dev`)",
        "",
        "> **Lưu ý:** Tài liệu này được sinh tự động từ trạng thái thực tế của database `mathcdt_dev` qua [`server/seed_demo_data.py`](../server/seed_demo_data.py). Tổng cộng có **34 tài khoản** (1 admin, 2 giảng viên, 31 học sinh chia làm 7 nhóm chân dung A–G).",
        "",
        "---",
        "",
        "## 1. Tài khoản Quản trị & Giảng viên",
        "",
        "| ID | Email | Vai trò | Mật khẩu | Ghi chú |",
        "| --- | --- | --- | --- | --- |",
    ]
    for acct in preexisting:
        if acct["role"] == "student":
            continue
        pw = "*(mật khẩu cũ trước khi seed)*"
        note = (
            "Quản trị viên — xem toàn bộ bài giao, 27 bài làm mẫu"
            if acct["role"] == "admin"
            else f"Giảng viên chính — tác giả 3 bài mẫu, đã giao {assign_by_teacher.get(acct['id'], 0)} bài"
        )
        lines.append(f"| `{acct['id']}` | `{acct['email']}` | `{acct['role']}` | {pw} | {note} |")
    for acct in new_teachers:
        lines.append(
            f"| `{acct['id']}` | `{acct['email']}` | `{acct['role']}` | `{password}` | "
            f"Giảng viên phụ — đã giao {assign_by_teacher.get(acct['id'], 0)} bài |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 2. Kịch bản gợi ý để demo AI Tạo & Giao bài cá nhân hóa",
        "",
        "| Nhóm | Tên nhóm | Số HS | Mục đích demo AI |",
        "| --- | --- | --- | --- |",
        "| **A** | Yếu / Mất gốc Đại số cơ bản | 5 | AI nhận diện lỗi lặp lại (chuyển vế sai dấu, phân phối, phân số) → sinh gói bài ôn nền tảng độ khó 1–2; thử prompt chỉnh sửa *\"hạ độ khó xuống mức 1\"*. |",
        "| **B** | Phụ thuộc trợ giảng AI | 4 | Có 3–4 lượt hỏi AI (`tutoring_exchanges`) và chưa tự giải độc lập → AI đề xuất bài tương đương yêu cầu làm không trợ giúp. |",
        "| **C** | Trung bình / Lỗ hổng cục bộ | 5 | Chọn cả nhóm → AI tạo **nhiều bài khác nhau cá nhân hóa cho từng em** đúng lỗ hổng tuần này (bậc hai, trị tuyệt đối, hữu tỉ, hệ PT, hình học). |",
        "| **D** | Khá / Chuyên đề THPT | 5 | AI tạo đồng loạt nhiều dạng toán (`derivative`, `integral`, `equation`, `evaluate`, `vector`) theo đúng chuyên đề mỗi em đang vướng. |",
        "| **E** | Giỏi / Thử thách nâng cao | 4 | Độ khó 2–3 đạt ~100% → demo tinh chỉnh ngữ cảnh *\"bỏ nhóm Giỏi ra khỏi bài cơ bản, tạo riêng bộ 3 bài thử thách độ khó 3\"*. |",
        "| **F** | Cold-start & Nghỉ học lâu | 6 | 3 em mới tinh (`0` bài) + 3 em nghỉ > 2 tuần có bài **quá hạn** → demo khởi tạo lộ trình mới và nhắc ôn tập. |",
        "| **G** | Chưa xác thực email | 2 | Bị khóa chọn khi giao bài (hiển thị nhãn *\"Chưa xác thực email\"*). |",
        "",
        "---",
        "",
        "## 3. Chi tiết 31 tài khoản Học sinh",
        "",
    ])

    group_titles = {
        "A": "Nhóm A — Yếu / Mất gốc Đại số cơ bản (5 học sinh)",
        "B": "Nhóm B — Phụ thuộc trợ giảng AI (4 học sinh)",
        "C": "Nhóm C — Trung bình / Lỗ hổng cục bộ (5 học sinh)",
        "D": "Nhóm D — Khá / Đang mở rộng chuyên đề THPT (5 học sinh)",
        "E": "Nhóm E — Giỏi / Sẵn sàng thử thách nâng cao (4 học sinh)",
        "F": "Nhóm F — Cold-start & Nghỉ học lâu ngày (6 học sinh)",
        "G": "Nhóm G — Chưa xác thực email (2 học sinh)",
    }

    for code in ("A", "B", "C", "D", "E", "F", "G"):
        members = students_by_group.get(code, [])
        if not members:
            continue
        lines.append(f"### {group_titles[code]}")
        lines.append("")
        lines.append("| ID | Email | Mật khẩu | Bài giao (Quá hạn) | Bài làm (Xong / Dở) | Hoạt động cuối | Kỹ năng vững | Lỗi ghi nhận | Lượt AI | Đặc điểm demo |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for acct in members:
            sid = acct["id"]
            email = acct["email"]
            pw = "*(mật khẩu cũ trước khi seed)*" if email == DEFAULT_STUDENT else f"`{password}`"
            info = student_insights[sid]
            assign_col = f"{info['assign_total']}" + (f" ({info['overdue']} quá hạn)" if info["overdue"] else "")
            att_col = f"{info['att_total']} ({info['att_done']} / {info['att_wip']})"
            mastered_col = ", ".join(info["mastered"]) if info["mastered"] else "—"
            errors_col = ", ".join(info["errors"]) if info["errors"] else "—"
            tutor_col = f"{info['tutor_total']}" + (f" (`{info['dep_skill']}`)" if info["dep_skill"] else "")
            lines.append(
                f"| `{sid}` | `{email}` | {pw} | {assign_col} | {att_col} | {info['last_active']} | "
                f"{mastered_col} | {errors_col} | {tutor_col} | {info['archetype'].summary_vi} |"
            )
        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")


def run_dry_run(conn: psycopg.Connection) -> int:
    accounts = _fetch_accounts(conn)
    if PRIMARY_TEACHER not in accounts:
        raise RuntimeError(f"Required primary teacher account {PRIMARY_TEACHER!r} not found.")
    exercises = _fetch_exercises(conn)
    active_assignments = _fetch_active_assignments(conn)
    attempt_keys = _fetch_attempt_keys(conn)

    planned_accounts = [
        email
        for email in (SECONDARY_TEACHER, *VERIFIED_STUDENTS, *UNVERIFIED_STUDENTS)
        if email not in accounts
    ]
    planned_exercises = [spec.exercise_key for spec in TEACHER_EXERCISES if spec.exercise_key not in exercises]

    planned_assignments = 0
    for spec in ASSIGNMENTS:
        student = accounts.get(spec.student_email)
        exercise = exercises.get(spec.exercise_key)
        if student is None or exercise is None:
            planned_assignments += 1
        elif (exercise["id"], student["id"]) not in active_assignments:
            planned_assignments += 1

    planned_attempts = 0
    planned_exchanges = 0
    existing_ex_keys = {
        (row["attempt_id"], row["client_request_key"])
        for row in conn.execute("select attempt_id, client_request_key from tutoring_exchanges").fetchall()
    }
    for spec in ATTEMPTS:
        student = accounts.get(spec.student_email)
        attempt_uuid = _deterministic_uuid(f"{spec.student_email}:{spec.exercise_key}:attempt")
        if student is None or (student["id"], attempt_uuid) not in attempt_keys:
            planned_attempts += 1
            planned_exchanges += len(spec.tutor_exchanges)
        else:
            att_row = conn.execute(
                "select id from practice_attempts where owner_id = %s and client_attempt_key = %s",
                (student["id"], attempt_uuid),
            ).fetchone()
            for t_idx in range(1, len(spec.tutor_exchanges) + 1):
                req_key = _deterministic_uuid(f"{spec.student_email}:{spec.exercise_key}:tutor:{t_idx}")
                if att_row is None or (att_row["id"], req_key) not in existing_ex_keys:
                    planned_exchanges += 1

    print("[DRY RUN] No changes written to database.")
    print(f"  Accounts to create       : {len(planned_accounts)}")
    print(f"  Exercises to create      : {len(planned_exercises)} ({planned_exercises})")
    print(f"  Assignments to add       : {planned_assignments}")
    print(f"  Attempts to create       : {planned_attempts}")
    print(f"  Tutor exchanges to create: {planned_exchanges}")
    print("Run with --apply to execute.")
    return 0


def run_apply(database_url: str, password: str) -> int:
    _ensure_stack_env()
    _check_stack_health()

    password_hash = hash_password(password)
    practice = PracticeService(PracticeRepository(database_url))
    anchor_now = datetime.now(timezone.utc)

    created_accounts = 0
    created_exercises = 0
    created_assignments = 0
    created_attempts = 0
    created_steps = 0
    created_exchanges = 0

    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        accounts = _fetch_accounts(conn)
        if PRIMARY_TEACHER not in accounts:
            raise RuntimeError(f"Required primary teacher account {PRIMARY_TEACHER!r} not found.")

        account_specs: list[tuple[str, str, bool]] = [
            (SECONDARY_TEACHER, "teacher", True),
            *((email, "student", True) for email in VERIFIED_STUDENTS),
            *((email, "student", False) for email in UNVERIFIED_STUDENTS),
        ]
        for email, role, verified in account_specs:
            if email in accounts:
                continue
            row = conn.execute(
                """
                insert into accounts (email, password_hash, role, verified_at)
                values (%s, %s, %s, case when %s then now() else null end)
                on conflict (email) do nothing
                returning id, email, role, verified_at
                """,
                (email, password_hash, role, verified),
            ).fetchone()
            if row is not None:
                accounts[email] = row
                created_accounts += 1
        conn.commit()
        accounts = _fetch_accounts(conn)
        exercises = _fetch_exercises(conn)

    teacher_actor = VerifiedAccount(accounts[PRIMARY_TEACHER]["id"], "teacher")
    for spec in TEACHER_EXERCISES:
        if spec.exercise_key in exercises:
            continue
        created = practice.create_exercise(
            teacher_actor,
            spec.exercise_key,
            spec.equation_text,
            problem_kind=spec.problem_kind,  # type: ignore[arg-type]
            statement=spec.statement,
            visibility=spec.visibility,  # type: ignore[arg-type]
            difficulty_rank=spec.difficulty_rank,
            primary_skill_key=spec.primary_skill_key,
        )
        exercises[created.exercise_key] = {
            "id": created.id,
            "exercise_key": created.exercise_key,
            "equation_text": created.equation_text,
            "visibility": created.visibility,
        }
        created_exercises += 1

    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        active_assignments = _fetch_active_assignments(conn)
        attempt_keys = _fetch_attempt_keys(conn)

        for spec in ASSIGNMENTS:
            if spec.student_email not in accounts or spec.assigner_email not in accounts:
                continue
            if spec.exercise_key not in exercises:
                raise RuntimeError(f"Missing exercise {spec.exercise_key!r} for assignment.")
            student_id = accounts[spec.student_email]["id"]
            assigner_id = accounts[spec.assigner_email]["id"]
            exercise_id = exercises[spec.exercise_key]["id"]
            if (exercise_id, student_id) in active_assignments:
                continue
            assigner_actor = VerifiedAccount(assigner_id, accounts[spec.assigner_email]["role"])
            assigned_items = practice.create_assignments(
                assigner_actor,
                [student_id],
                exercise_id=exercise_id,
                note=spec.note,
                due_at=anchor_now + timedelta(hours=spec.due_hours),
            )
            if spec.assigned_days_ago > 0 and assigned_items:
                assigned_at = anchor_now - timedelta(days=spec.assigned_days_ago)
                conn.execute(
                    "update exercise_assignments set assigned_at = %s where id = %s",
                    (assigned_at, int(assigned_items[0].id)),
                )
                conn.commit()
            active_assignments.add((exercise_id, student_id))
            created_assignments += 1

    # Group attempts by student so each student runs sequentially while students run in parallel.
    by_student: dict[str, list[AttemptSpec]] = {}
    for spec in ATTEMPTS:
        if spec.student_email in accounts:
            by_student.setdefault(spec.student_email, []).append(spec)

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [
            executor.submit(
                _seed_student_attempts,
                database_url,
                email,
                accounts[email]["id"],
                specs,
                exercises,
                attempt_keys,
                anchor_now,
            )
            for email, specs in by_student.items()
        ]
        for future in as_completed(futures):
            att_c, step_c, ex_c = future.result()
            created_attempts += att_c
            created_steps += step_c
            created_exchanges += ex_c

    write_demo_accounts_doc(database_url, password, DOCS_PATH)

    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        role_counts = conn.execute(
            """
            select role, (verified_at is not null) as verified, count(*) as total
            from accounts
            group by role, (verified_at is not null)
            order by role, verified desc
            """
        ).fetchall()
        obs_count = conn.execute("select count(*) as total from error_observations").fetchone()["total"]
        distinct_obs = conn.execute(
            "select count(distinct error_pattern_id) as total from error_observations"
        ).fetchone()["total"]
        assign_count = conn.execute(
            "select count(*) as total from exercise_assignments where revoked_at is null"
        ).fetchone()["total"]
        tutor_count = conn.execute(
            "select count(*) as total from tutoring_exchanges where status = 'published'"
        ).fetchone()["total"]
        embed_count = conn.execute("select count(*) as total from exercise_embeddings").fetchone()["total"]

    print("[APPLIED] Demo seed completed.")
    print(f"  New accounts created       : {created_accounts}")
    print(f"  New exercises created      : {created_exercises}")
    print(f"  New assignments created    : {created_assignments}")
    print(f"  New attempts created       : {created_attempts}")
    print(f"  New steps submitted        : {created_steps}")
    print(f"  New tutor exchanges created: {created_exchanges}")
    print("Database totals:")
    for row in role_counts:
        status = "verified" if row["verified"] else "unverified"
        print(f"  accounts ({row['role']}, {status}): {row['total']}")
    print(f"  active assignments         : {assign_count}")
    print(f"  published tutor exchanges  : {tutor_count}")
    print(f"  error_observations         : {obs_count} (across {distinct_obs} distinct patterns)")
    print(f"  exercise_embeddings        : {embed_count}")
    print(f"  Updated docs               : {DOCS_PATH}")
    print(f"Demo login password for newly created accounts: {password}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed demo accounts, assignments, and attempts.")
    parser.add_argument("--apply", action="store_true", help="Write demo data (default is dry-run).")
    parser.add_argument("--write-docs", action="store_true", help="Regenerate docs/demo-accounts.md from current DB.")
    parser.add_argument("--password", default="Demo@1234", help="Password for newly created demo accounts.")
    parser.add_argument(
        "--allow-any-db",
        action="store_true",
        help="Allow running against a database other than mathcdt_dev.",
    )
    args = parser.parse_args()

    database_url = _load_env_setting("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set in environment or .env.")
    _assert_target_db(database_url, allow_any_db=args.allow_any_db)

    if args.write_docs and not args.apply:
        write_demo_accounts_doc(database_url, args.password, DOCS_PATH)
        print(f"Updated {DOCS_PATH}")
        return 0
    if not args.apply:
        with psycopg.connect(database_url, row_factory=dict_row) as conn:
            return run_dry_run(conn)
    return run_apply(database_url, args.password)


if __name__ == "__main__":
    raise SystemExit(main())
