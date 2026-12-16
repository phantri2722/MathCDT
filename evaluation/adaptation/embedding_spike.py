"""Phase B0 offline embedding spike: Pedagogical Document + Step 0 & Step 1 DEC03 artifacts."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
from statistics import mean
from time import perf_counter
from typing import Any

from server.seed_adaptation_catalog import read_catalog
from server.src.modules.recommendations.service import PRACTICE_ORDER

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent
MODEL_ID = "gemini-embedding-001"
DIMENSIONS = 256
TASK_TYPE = "SEMANTIC_SIMILARITY"
BLIND_SEED = 20261216


@dataclass(frozen=True)
class CatalogExercise:
    id: int
    exercise_key: str
    equation_text: str
    problem_kind: str
    assume_pos: bool
    statement: str | None
    primary_skill_key: str
    secondary_skill_keys: tuple[str, ...]
    difficulty_rank: int


def _extract_structural_features(equation_text: str) -> list[str]:
    features: list[str] = []
    if "/" in equation_text:
        features.append("phân số / phép chia")
    if "sqrt" in equation_text:
        features.append("căn thức")
    if "^" in equation_text:
        features.append("lũy thừa")
    if any(op in equation_text for op in ("<=", ">=", "<", ">")):
        features.append("bất đẳng thức")
    elif "=" in equation_text:
        features.append("quan hệ đẳng thức")
    if re.search(r"\b(and|or)\b", equation_text):
        features.append("hệ điều kiện")
    if "abs" in equation_text:
        features.append("giá trị tuyệt đối")
    if any(fn in equation_text for fn in ("sin", "cos", "tan")):
        features.append("hàm lượng giác")
    if any(fn in equation_text for fn in ("exp", "ln", "lg", "logbase")):
        features.append("mũ và logarit")
    if any(fn in equation_text for fn in ("binomial", "C(", "!")):
        features.append("tổ hợp / giai thừa")
    if any(fn in equation_text for fn in ("gcd", "lcm")):
        features.append("ước chung / bội chung")
    if "[" in equation_text:
        features.append("vectơ")
    if any(tok in equation_text for tok in ("{", "union", "intersection", "setdifference")):
        features.append("tập hợp")
    return features


def build_pedagogical_document(
    exercise_key: str,
    row: dict[str, Any],
    skills_map: dict[str, str],
    description_map: dict[str, str | None] | None = None,
) -> str:
    """Build a concept-focused Vietnamese pedagogical document without repeating problem_kind."""
    primary_key = row["primary_skill_key"]
    primary_name = skills_map.get(primary_key, primary_key)
    lines = [f"Kỹ năng chính: {primary_name} ({primary_key})"]

    desc = (description_map or {}).get(primary_key)
    if desc is not None and desc.strip():
        lines.append(f"Mô tả kỹ năng: {desc.strip()}")

    secondary_keys = row.get("secondary_skill_keys") or []
    if secondary_keys:
        sec_labels = [f"{skills_map.get(k, k)} ({k})" for k in secondary_keys]
        lines.append(f"Kỹ năng phụ: {', '.join(sec_labels)}")

    statement = row.get("statement")
    if statement is not None and statement.strip():
        lines.append(f"Đề bài: {statement.strip()}")

    lines.append(f"Biểu thức toán học: {row['equation_text']}")
    features = _extract_structural_features(row["equation_text"])
    if features:
        lines.append(f"Đặc trưng cấu trúc: {', '.join(features)}")
    if row.get("assume_pos"):
        lines.append("Giả thiết: biến nhận giá trị dương")
    lines.append(f"Mã định danh: {exercise_key}")
    return "\n".join(lines)


def compute_content_hash(document: str) -> str:
    return hashlib.sha256(document.encode("utf-8")).hexdigest()


def _l2_normalize(vector: list[float] | tuple[float, ...]) -> list[float]:
    norm = math.sqrt(math.sumprod(vector, vector))
    if norm == 0.0:
        return [0.0 for _ in vector]
    return [float(x / norm) for x in vector]


def _resolve_gemini_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key and key != "change_me":
        return key
    env_path = ROOT / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            name, sep, val = line.partition("=")
            if sep and name.strip() == "GEMINI_API_KEY":
                candidate = val.strip()
                if candidate and candidate != "change_me":
                    return candidate
    raise RuntimeError("GEMINI_API_KEY is missing or set to placeholder")


def embed_catalog_offline(
    catalog: dict[str, Any],
    output_path: Path,
    *,
    skip_embed: bool = False,
    model_id: str = MODEL_ID,
    dimensions: int = DIMENSIONS,
) -> dict[str, list[float]]:
    """Embed all 170 catalog exercises into a local JSON file, idempotent by content_hash."""
    skills_map: dict[str, str] = catalog["skills"]
    existing_records: dict[str, dict[str, Any]] = {}
    if output_path.is_file():
        payload = json.loads(output_path.read_text(encoding="utf-8"))
        if payload.get("model_id") == model_id and payload.get("dimensions") == dimensions:
            existing_records = payload.get("exercises", {})

    docs: dict[str, tuple[str, str]] = {}
    to_embed: list[tuple[str, str, str]] = []
    for ex_key, row in catalog["exercises"].items():
        doc = build_pedagogical_document(ex_key, row, skills_map)
        c_hash = compute_content_hash(doc)
        docs[ex_key] = (doc, c_hash)
        cached = existing_records.get(ex_key)
        if cached and cached.get("content_hash") == c_hash and len(cached.get("embedding", [])) == dimensions:
            continue
        to_embed.append((ex_key, doc, c_hash))

    if to_embed and skip_embed:
        raise RuntimeError(f"--skip-embed set but {len(to_embed)} exercises need embedding")

    records = dict(existing_records)
    if to_embed:
        import time
        from google import genai
        from google.genai import errors, types

        client = genai.Client(api_key=_resolve_gemini_api_key())
        batch_size = 80
        for start in range(0, len(to_embed), batch_size):
            batch = to_embed[start : start + batch_size]
            for attempt in range(3):
                try:
                    response = client.models.embed_content(
                        model=model_id,
                        contents=[item[1] for item in batch],
                        config=types.EmbedContentConfig(
                            task_type=TASK_TYPE,
                            output_dimensionality=dimensions,
                        ),
                    )
                    break
                except errors.ClientError as exc:
                    if exc.code == 429 and attempt < 2:
                        time.sleep(65)
                        continue
                    raise
            for (ex_key, doc, c_hash), emb_obj in zip(batch, response.embeddings, strict=True):
                vec = _l2_normalize(emb_obj.values)
                if len(vec) != dimensions:
                    raise RuntimeError(f"Expected {dimensions} dimensions, got {len(vec)} for {ex_key}")
                records[ex_key] = {
                    "content_hash": c_hash,
                    "embedding": vec,
                    "source_text": doc,
                }
            # Persist incrementally so free-tier quota pauses never lose completed batches.
            partial_payload = {
                "model_id": model_id,
                "dimensions": dimensions,
                "task_type": TASK_TYPE,
                "count": len(records),
                "exercises": {key: records[key] for key in catalog["exercises"] if key in records},
            }
            output_path.write_text(json.dumps(partial_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            if start + batch_size < len(to_embed):
                time.sleep(65)

    output_payload = {
        "model_id": model_id,
        "dimensions": dimensions,
        "task_type": TASK_TYPE,
        "count": len(records),
        "exercises": {key: records[key] for key in catalog["exercises"]},
    }
    output_path.write_text(json.dumps(output_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {key: records[key]["embedding"] for key in catalog["exercises"]}


def _load_catalog_exercises(catalog: dict[str, Any]) -> list[CatalogExercise]:
    return [
        CatalogExercise(
            id=idx,
            exercise_key=key,
            equation_text=row["equation_text"],
            problem_kind=row["problem_kind"],
            assume_pos=bool(row.get("assume_pos", False)),
            statement=row.get("statement"),
            primary_skill_key=row["primary_skill_key"],
            secondary_skill_keys=tuple(row.get("secondary_skill_keys") or ()),
            difficulty_rank=int(row["difficulty_rank"]),
        )
        for idx, (key, row) in enumerate(catalog["exercises"].items(), start=1)
    ]


def _practice_rank(exercise_key: str, order_map: dict[str, int]) -> int:
    return order_map.get(exercise_key, len(order_map))


def _select_control_same_kind(
    source: CatalogExercise,
    unattempted: list[CatalogExercise],
    order_map: dict[str, int],
) -> CatalogExercise | None:
    same_kind = [ex for ex in unattempted if ex.problem_kind == source.problem_kind]
    if same_kind:
        return min(same_kind, key=lambda ex: ex.id)
    if not unattempted:
        return None
    return min(unattempted, key=lambda ex: (_practice_rank(ex.exercise_key, order_map), ex.id))


def _select_embedding_candidate(
    source: CatalogExercise,
    unattempted: list[CatalogExercise],
    vectors: dict[str, list[float]],
    order_map: dict[str, int],
    *,
    same_kind: bool,
    mastered_skills: set[str] | None = None,
) -> tuple[CatalogExercise | None, float | None]:
    pool = [ex for ex in unattempted if not same_kind or ex.problem_kind == source.problem_kind]
    if not pool:
        return None, None
    src_vec = vectors[source.exercise_key]
    mastered = mastered_skills or set()
    scored = []
    for ex in pool:
        sim = math.sumprod(src_vec, vectors[ex.exercise_key])
        is_mastered = ex.primary_skill_key in mastered
        scored.append((is_mastered, -sim, _practice_rank(ex.exercise_key, order_map), ex.id, ex, sim))
    chosen = min(scored, key=lambda item: item[:4])
    return chosen[4], round(chosen[5], 4)


def _is_jump_level_risk(src_kind: str, dst_kind: str) -> bool:
    step_kinds = {"equation", "evaluate", "expand", "factor", "prime_factor"}
    calculus_kinds = {"derivative", "integral"}
    return (src_kind in step_kinds and dst_kind in calculus_kinds) or (
        src_kind in calculus_kinds and dst_kind in step_kinds
    )


def run_step0_benchmark(
    catalog: dict[str, Any],
    vectors: dict[str, list[float]],
    *,
    practice_order: tuple[str, ...] = PRACTICE_ORDER,
) -> dict[str, Any]:
    """Run Step 0 automated benchmark across switching, A2 vs A3, mastered_avoid, and latency."""
    exercises = _load_catalog_exercises(catalog)
    order_map = {key: idx for idx, key in enumerate(practice_order)}
    by_skill: dict[str, list[CatalogExercise]] = {}
    for ex in exercises:
        by_skill.setdefault(ex.primary_skill_key, []).append(ex)

    three_ex_skills = sorted(k for k, items in by_skill.items() if len(items) == 3)
    multi_skill_26 = sorted(
        k for k, items in by_skill.items() if items[0].problem_kind in ("equation", "evaluate")
    )
    four_plus_skills = sorted(k for k, items in by_skill.items() if len(items) >= 4)

    # Suite 1: 22 3-exercise skills (same_kind vs Control, and cross_kind ablation)
    suite_22_rows = []
    for skill_key in three_ex_skills:
        source = by_skill[skill_key][0]
        unattempted = [ex for ex in exercises if ex.primary_skill_key != skill_key]
        ctrl = _select_control_same_kind(source, unattempted, order_map)
        emb_same, sim_same = _select_embedding_candidate(source, unattempted, vectors, order_map, same_kind=True)
        emb_cross, sim_cross = _select_embedding_candidate(source, unattempted, vectors, order_map, same_kind=False)
        suite_22_rows.append({
            "source_skill": skill_key,
            "source_exercise": source,
            "control": ctrl,
            "emb_same": emb_same,
            "sim_same": sim_same,
            "emb_cross": emb_cross,
            "sim_cross": sim_cross,
            "same_differs_control": ctrl is not None and emb_same is not None and ctrl.id != emb_same.id,
            "cross_differs_same": emb_same is not None and emb_cross is not None and emb_same.id != emb_cross.id,
            "cross_changed_kind": emb_cross is not None and emb_cross.problem_kind != source.problem_kind,
            "cross_jump_risk": emb_cross is not None and _is_jump_level_risk(source.problem_kind, emb_cross.problem_kind),
        })

    # Suite 2: 26 multi-skill problem_kind skills (equation + evaluate)
    suite_26_rows = []
    for skill_key in multi_skill_26:
        source = by_skill[skill_key][0]
        unattempted = [ex for ex in exercises if ex.primary_skill_key != skill_key]
        ctrl = _select_control_same_kind(source, unattempted, order_map)
        emb_same, sim_same = _select_embedding_candidate(source, unattempted, vectors, order_map, same_kind=True)
        suite_26_rows.append({
            "source_skill": skill_key,
            "source_exercise": source,
            "control": ctrl,
            "emb_same": emb_same,
            "sim_same": sim_same,
            "same_differs_control": ctrl is not None and emb_same is not None and ctrl.id != emb_same.id,
        })

    # Suite 3: A2 (most recent attempt globally) vs A3 (highest-priority target skill) on 22 skills
    # Target skill S has an earlier error/low mastery (exhausted); secondary skill T is most recent (also exhausted).
    a2_vs_a3_diffs = 0
    a2_vs_a3_rows = []
    for idx, skill_s in enumerate(three_ex_skills):
        skill_t = three_ex_skills[(idx + 1) % len(three_ex_skills)]
        src_s = by_skill[skill_s][0]
        src_t = by_skill[skill_t][0]
        unattempted = [ex for ex in exercises if ex.primary_skill_key not in (skill_s, skill_t)]
        pick_a3, _ = _select_embedding_candidate(src_s, unattempted, vectors, order_map, same_kind=True)
        pick_a2, _ = _select_embedding_candidate(src_t, unattempted, vectors, order_map, same_kind=True)
        differs = pick_a3 is not None and pick_a2 is not None and pick_a3.id != pick_a2.id
        if differs:
            a2_vs_a3_diffs += 1
        a2_vs_a3_rows.append({
            "target_skill": skill_s,
            "recent_skill": skill_t,
            "pick_a3": pick_a3,
            "pick_a2": pick_a2,
            "differs": differs,
        })

    # Suite 4: is_mastered_skill impact on 26 multi-skill switching cases
    # Synthetic history: 3 positive, 0 negative on every 4+-exercise skill (except source_skill which is exhausted)
    mastered_diffs = 0
    mastered_rows = []
    for skill_key in multi_skill_26:
        source = by_skill[skill_key][0]
        mastered_set = {k for k in four_plus_skills if k != skill_key}
        attempted_ids = {ex.id for ex in by_skill[skill_key]}
        for k in mastered_set:
            attempted_ids.update(ex.id for ex in by_skill[k][:3])
        unattempted = [ex for ex in exercises if ex.id not in attempted_ids]
        pick_base, _ = _select_embedding_candidate(source, unattempted, vectors, order_map, same_kind=True)
        pick_mast, _ = _select_embedding_candidate(
            source, unattempted, vectors, order_map, same_kind=True, mastered_skills=mastered_set,
        )
        differs = pick_base is not None and pick_mast is not None and pick_base.id != pick_mast.id
        if differs:
            mastered_diffs += 1
        mastered_rows.append({
            "source_skill": skill_key,
            "pick_base": pick_base,
            "pick_mastered": pick_mast,
            "differs": differs,
        })

    # Scoring latency benchmark on 170 x 256
    src_vec = vectors[exercises[0].exercise_key]
    all_vecs = [vectors[ex.exercise_key] for ex in exercises]
    latencies_ms = []
    for _ in range(500):
        t0 = perf_counter()
        _ = [math.sumprod(src_vec, v) for v in all_vecs]
        latencies_ms.append((perf_counter() - t0) * 1000.0)
    latencies_sorted = sorted(latencies_ms)
    mean_ms = round(mean(latencies_sorted), 4)
    p95_ms = round(latencies_sorted[int(0.95 * len(latencies_sorted))], 4)

    diff_22 = sum(1 for r in suite_22_rows if r["same_differs_control"])
    diff_26 = sum(1 for r in suite_26_rows if r["same_differs_control"])
    return {
        "counts": {
            "total_exercises": len(exercises),
            "three_ex_skills": len(three_ex_skills),
            "multi_skill_26": len(multi_skill_26),
            "four_plus_skills": len(four_plus_skills),
        },
        "suite_22": {
            "total": len(suite_22_rows),
            "diff_vs_control": diff_22,
            "diff_rate": diff_22 / len(suite_22_rows) if suite_22_rows else 0.0,
            "cross_differs_same": sum(1 for r in suite_22_rows if r["cross_differs_same"]),
            "cross_changed_kind": sum(1 for r in suite_22_rows if r["cross_changed_kind"]),
            "cross_jump_risk": sum(1 for r in suite_22_rows if r["cross_jump_risk"]),
            "rows": suite_22_rows,
        },
        "suite_26": {
            "total": len(suite_26_rows),
            "diff_vs_control": diff_26,
            "diff_rate": diff_26 / len(suite_26_rows) if suite_26_rows else 0.0,
            "rows": suite_26_rows,
        },
        "a2_vs_a3": {
            "total": len(a2_vs_a3_rows),
            "diff_count": a2_vs_a3_diffs,
            "diff_rate": a2_vs_a3_diffs / len(a2_vs_a3_rows) if a2_vs_a3_rows else 0.0,
            "rows": a2_vs_a3_rows,
        },
        "mastered_avoid": {
            "total": len(mastered_rows),
            "diff_count": mastered_diffs,
            "diff_rate": mastered_diffs / len(mastered_rows) if mastered_rows else 0.0,
            "rows": mastered_rows,
        },
        "latency_ms": {"mean": mean_ms, "p95": p95_ms},
    }


def _format_exercise_block(ex: CatalogExercise, skills_map: dict[str, str]) -> list[str]:
    skill_name = skills_map.get(ex.primary_skill_key, ex.primary_skill_key)
    lines = [
        f"- **Mã bài**: `{ex.exercise_key}` · **Kỹ năng**: {skill_name} (`{ex.primary_skill_key}`) · **Dạng**: `{ex.problem_kind}`",
        f"- **Biểu thức**: `{ex.equation_text}`",
    ]
    if ex.statement:
        lines.append(f"- **Đề bài lời văn**: {ex.statement}")
    return lines


def write_step0_report(report_path: Path, results: dict[str, Any], catalog: dict[str, Any]) -> None:
    s22 = results["suite_22"]
    s26 = results["suite_26"]
    a23 = results["a2_vs_a3"]
    mast = results["mastered_avoid"]
    lat = results["latency_ms"]
    pass_gate_22 = s22["diff_rate"] >= 0.20
    pass_gate_26 = s26["diff_rate"] >= 0.20

    lines = [
        "# Báo cáo Phase B0 — Bước 0 (Offline Embedding Spike)",
        "",
        f"- **Model**: `{MODEL_ID}` (`{TASK_TYPE}`, `{DIMENSIONS}` chiều, L2-normalized)",
        f"- **Kho bài**: {results['counts']['total_exercises']} bài seed công khai (`server/seeds/adaptation_catalog.json`)",
        f"- **Độ trễ scoring (`170 × 256` bằng `math.sumprod`, 500 lượt)**: mean `{lat['mean']} ms`, p95 `{lat['p95']} ms` (ngân sách Plan v6: `<= +1.0 ms`)",
        "",
        "## 1. Tóm tắt cổng dừng Bước 0",
        "",
        "| Kiểm chứng | Kết quả | Ngưỡng Plan v6 | Kết luận |",
        "| --- | ---: | ---: | --- |",
        f"| Khác biệt `Emb_A3_same_kind` vs `Control_same_kind` (22 kỹ năng 3-bài) | {s22['diff_vs_control']}/{s22['total']} ({s22['diff_rate']:.1%}) | >= 20% | {'ĐẠT' if pass_gate_22 else 'DỪNG'} |",
        f"| Khác biệt `Emb_A3_same_kind` vs `Control_same_kind` (26 kỹ năng đa kỹ năng) | {s26['diff_vs_control']}/{s26['total']} ({s26['diff_rate']:.1%}) | >= 20% | {'ĐẠT' if pass_gate_26 else 'DỪNG'} |",
        f"| Khác biệt `A2` vs `A3` (22 kỹ năng 3-bài, trace đa kỹ năng) | {a23['diff_count']}/{a23['total']} ({a23['diff_rate']:.1%}) | Tạo khác biệt rõ | {'Giữ A3' if a23['diff_count'] > 0 else 'Rút gọn về A2'} |",
        f"| Tác động `is_mastered_skill` (26 ca, phủ 15 kỹ năng >= 4 bài) | {mast['diff_count']}/{mast['total']} ({mast['diff_rate']:.1%}) | >= 10% | {'Giữ is_mastered_skill' if mast['diff_rate'] >= 0.10 else 'Rút gọn bỏ is_mastered_skill'} |",
        f"| Ablation `Emb_A3_cross_kind` đổi `problem_kind` (22 kỹ năng) | {s22['cross_changed_kind']}/{s22['total']} (rủi ro vượt cấp: {s22['cross_jump_risk']}) | Theo dõi định tính | Tách bảng ablation riêng |",
        "",
        "## 2. Chi tiết 22 kỹ năng 3-bài (`same_kind` vs `Control_same_kind` & `cross_kind` ablation)",
        "",
        "| Kỹ năng nguồn | Kind | `Control_same_kind` | `Emb_A3_same_kind` (cos) | Khác Control? | `Emb_A3_cross_kind` (cos) | Ghi chú cross-kind |",
        "| --- | --- | --- | --- | :---: | --- | --- |",
    ]
    for r in s22["rows"]:
        src = r["source_exercise"]
        ctrl = r["control"]
        same = r["emb_same"]
        cross = r["emb_cross"]
        note = "nhảy vượt cấp" if r["cross_jump_risk"] else ("đổi kind" if r["cross_changed_kind"] else "cùng kind")
        lines.append(
            f"| `{r['source_skill']}` | `{src.problem_kind}` | `{ctrl.exercise_key}` | "
            f"`{same.exercise_key}` ({r['sim_same']}) | {'Có' if r['same_differs_control'] else 'Không'} | "
            f"`{cross.exercise_key}` ({r['sim_cross']}) | {note} |"
        )

    lines.extend([
        "",
        "## 3. Chi tiết 26 kỹ năng đa kỹ năng (`equation` + `evaluate`)",
        "",
        "| Kỹ năng nguồn | Kind | `Control_same_kind` | `Emb_A3_same_kind` (cos) | Khác Control? |",
        "| --- | --- | --- | --- | :---: |",
    ])
    for r in s26["rows"]:
        src = r["source_exercise"]
        ctrl = r["control"]
        same = r["emb_same"]
        lines.append(
            f"| `{r['source_skill']}` | `{src.problem_kind}` | `{ctrl.exercise_key}` | "
            f"`{same.exercise_key}` ({r['sim_same']}) | {'Có' if r['same_differs_control'] else 'Không'} |"
        )

    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_step1_blind_materials(
    out_dir: Path,
    results: dict[str, Any],
    catalog: dict[str, Any],
    *,
    seed: int = BLIND_SEED,
) -> dict[str, Any]:
    """Export Step 1 blind evaluation sheets (no Control/Emb leakage) and answer key."""
    skills_map: dict[str, str] = catalog["skills"]
    rng = random.Random(seed)

    # Primary comparison: 26 multi-skill sources (Emb_A3_same_kind vs Control_same_kind), 1 pair per source skill
    disagreements = [r for r in results["suite_26"]["rows"] if r["same_differs_control"]]
    main_lines = [
        "# Bước 1 — Chấm mù theo cặp (Nhánh chính cùng `problem_kind`)",
        "",
        f"- **Đơn vị phân tích độc lập**: Kỹ năng nguồn ({len(disagreements)} cặp bất đồng từ tập 26 kỹ năng `equation`/`evaluate`; các cặp trùng nhau được loại trước khi chấm).",
        "- **Thang chấm 3 mức**: `A tốt hơn` | `B tốt hơn` | `Ngang nhau`",
        "- **Rubric chấm \"tốt hơn\"**:",
        "  1. Cùng chủ đề / mạch kiến thức toán học liên quan trực tiếp với kỹ năng nguồn.",
        "  2. Không nhảy vượt cấp kiến thức một cách đột ngột.",
        "  3. Phù hợp để học sinh luyện nối tiếp ngay sau khi làm hết bài của kỹ năng nguồn.",
        "- **Quy tắc gộp 2 reviewer**: Cả 2 cùng chọn một phương án → tính thắng; 2 người chọn ngược nhau hoặc 1 thắng + 1 hòa → chuyển reviewer thứ 3 phân xử (hoặc tính hòa để bảo thủ).",
        "- **Ngưỡng kiểm định dấu có hướng ($p < 0.05$, phương án thắng > đối chứng trên `n` cặp không hòa)**: `n=12: >=10`, `n=15: >=12`, `n=20: >=15`, `n=22: >=17`, `n=26: >=19`.",
        "",
    ]

    answer_key: dict[str, Any] = {"seed": seed, "primary_pairs": [], "cross_kind_pairs": []}
    for idx, r in enumerate(disagreements, start=1):
        src: CatalogExercise = r["source_exercise"]
        ctrl: CatalogExercise = r["control"]
        emb: CatalogExercise = r["emb_same"]
        emb_is_a = rng.choice((True, False))
        opt_a, opt_b = (emb, ctrl) if emb_is_a else (ctrl, emb)
        answer_key["primary_pairs"].append({
            "pair_id": idx,
            "source_skill": r["source_skill"],
            "A": "emb_same_kind" if emb_is_a else "control_same_kind",
            "B": "control_same_kind" if emb_is_a else "emb_same_kind",
            "A_key": opt_a.exercise_key,
            "B_key": opt_b.exercise_key,
        })
        main_lines.extend([
            f"## Cặp {idx}: Kỹ năng nguồn `{r['source_skill']}`",
            "",
            "**Bài nguồn vừa luyện hết kho:**",
            *_format_exercise_block(src, skills_map),
            "",
            "**Phương án A:**",
            *_format_exercise_block(opt_a, skills_map),
            "",
            "**Phương án B:**",
            *_format_exercise_block(opt_b, skills_map),
            "",
            "- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `__________`",
            "- **Ghi chú ngắn (nếu có)**: ",
            "",
            "---",
            "",
        ])

    blind_path = out_dir / "b0_step1_blind_pairs.md"
    blind_path.write_text("\n".join(main_lines), encoding="utf-8")

    # Separate ablation sheet: Emb_A3_same_kind vs Emb_A3_cross_kind on 22 3-exercise skills
    cross_disagreements = [r for r in results["suite_22"]["rows"] if r["cross_differs_same"]]
    cross_lines = [
        "# Bước 1 (Ablation tách riêng) — Cùng `problem_kind` vs Xuyên `problem_kind`",
        "",
        f"- Số cặp bất đồng trên 22 kỹ năng 3-bài: {len(cross_disagreements)}.",
        "- Thang chấm 3 mức: `A tốt hơn` | `B tốt hơn` | `Ngang nhau` (cùng rubric ở bảng chính).",
        "",
    ]
    for idx, r in enumerate(cross_disagreements, start=1):
        src = r["source_exercise"]
        same = r["emb_same"]
        cross = r["emb_cross"]
        cross_is_a = rng.choice((True, False))
        opt_a, opt_b = (cross, same) if cross_is_a else (same, cross)
        answer_key["cross_kind_pairs"].append({
            "pair_id": idx,
            "source_skill": r["source_skill"],
            "A": "emb_cross_kind" if cross_is_a else "emb_same_kind",
            "B": "emb_same_kind" if cross_is_a else "emb_cross_kind",
            "A_key": opt_a.exercise_key,
            "B_key": opt_b.exercise_key,
        })
        cross_lines.extend([
            f"## Cặp {idx}: Kỹ năng nguồn `{r['source_skill']}`",
            "",
            "**Bài nguồn vừa luyện hết kho:**",
            *_format_exercise_block(src, skills_map),
            "",
            "**Phương án A:**",
            *_format_exercise_block(opt_a, skills_map),
            "",
            "**Phương án B:**",
            *_format_exercise_block(opt_b, skills_map),
            "",
            "- **Đánh giá của bạn** (`A tốt hơn` / `B tốt hơn` / `Ngang nhau`): `__________`",
            "",
            "---",
            "",
        ])

    cross_path = out_dir / "b0_step1_cross_kind_ablation.md"
    cross_path.write_text("\n".join(cross_lines), encoding="utf-8")

    key_path = out_dir / "b0_step1_answer_key.json"
    key_path.write_text(json.dumps(answer_key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return answer_key


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-embed", action="store_true", help="Reuse existing b0_embeddings.json without API calls.")
    args = parser.parse_args()

    catalog = read_catalog()
    embeddings_path = OUT_DIR / "b0_embeddings.json"
    vectors = embed_catalog_offline(catalog, embeddings_path, skip_embed=args.skip_embed)
    results = run_step0_benchmark(catalog, vectors)

    report_path = OUT_DIR / "b0_step0_report.md"
    write_step0_report(report_path, results, catalog)

    exported_step1 = False
    if results["suite_22"]["diff_rate"] >= 0.20 or results["suite_26"]["diff_rate"] >= 0.20:
        export_step1_blind_materials(OUT_DIR, results, catalog)
        exported_step1 = True

    print(json.dumps({
        "embedded_count": len(vectors),
        "suite_22_diff": f"{results['suite_22']['diff_vs_control']}/{results['suite_22']['total']} ({results['suite_22']['diff_rate']:.1%})",
        "suite_26_diff": f"{results['suite_26']['diff_vs_control']}/{results['suite_26']['total']} ({results['suite_26']['diff_rate']:.1%})",
        "a2_vs_a3_diff": f"{results['a2_vs_a3']['diff_count']}/{results['a2_vs_a3']['total']} ({results['a2_vs_a3']['diff_rate']:.1%})",
        "mastered_avoid_diff": f"{results['mastered_avoid']['diff_count']}/{results['mastered_avoid']['total']} ({results['mastered_avoid']['diff_rate']:.1%})",
        "cross_kind_changed": f"{results['suite_22']['cross_changed_kind']}/{results['suite_22']['total']}",
        "cross_kind_jump_risk": results["suite_22"]["cross_jump_risk"],
        "latency_ms": results["latency_ms"],
        "exported_step1": exported_step1,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
