"""Offline unit tests for the Phase B0 embedding spike."""

import math
from pathlib import Path

from evaluation.adaptation.embedding_spike import (
    build_pedagogical_document,
    compute_content_hash,
    export_step1_blind_materials,
    run_step0_benchmark,
)
from server.seed_adaptation_catalog import read_catalog


def test_build_pedagogical_document_handles_empty_description_and_is_deterministic():
    row = {
        "equation_text": "x^2 - 4 = 0",
        "problem_kind": "equation",
        "assume_pos": False,
        "statement": None,
        "primary_skill_key": "quadratic-equation",
        "secondary_skill_keys": [],
        "difficulty_rank": 2,
    }
    skills = {"quadratic-equation": "Giải phương trình bậc hai"}

    doc_none = build_pedagogical_document("quad-1", row, skills, description_map={"quadratic-equation": None})
    doc_blank = build_pedagogical_document("quad-1", row, skills, description_map={"quadratic-equation": "   "})

    assert doc_none == doc_blank
    assert "None" not in doc_none
    assert "\n\n" not in doc_none
    assert "Mô tả kỹ năng:" not in doc_none
    assert compute_content_hash(doc_none) == compute_content_hash(doc_blank)

    doc_with_desc = build_pedagogical_document(
        "quad-1", row, skills, description_map={"quadratic-equation": "  Phương trình có x^2  "}
    )
    assert "Mô tả kỹ năng: Phương trình có x^2" in doc_with_desc
    assert compute_content_hash(doc_with_desc) != compute_content_hash(doc_none)


def test_step0_benchmark_and_step1_blind_export_on_deterministic_vectors(tmp_path: Path):
    catalog = read_catalog()
    keys = list(catalog["exercises"].keys())
    # Assign deterministic unit vectors in R^4 so every exercise has a well-defined cosine similarity
    vectors = {}
    for idx, key in enumerate(keys):
        row = catalog["exercises"][key]
        # Give same-kind pairs structured angles so embedding differs from id-order control
        angle = (idx * 0.37) + (0.05 if row["problem_kind"] == "equation" else 1.2)
        v = [math.cos(angle), math.sin(angle), math.cos(angle * 0.5), math.sin(angle * 0.5)]
        norm = math.sqrt(math.sumprod(v, v))
        vectors[key] = [x / norm for x in v]

    results = run_step0_benchmark(catalog, vectors)
    assert results["counts"]["total_exercises"] == 170
    assert results["counts"]["three_ex_skills"] == 22
    assert results["counts"]["multi_skill_26"] == 26
    assert results["counts"]["four_plus_skills"] == 15

    # Verify same_kind constraint holds for both Control_same_kind and Emb_A3_same_kind
    for row in results["suite_22"]["rows"]:
        assert row["control"].problem_kind == row["source_exercise"].problem_kind
        assert row["emb_same"].problem_kind == row["source_exercise"].problem_kind
        assert row["control"].primary_skill_key != row["source_skill"]
        assert row["emb_same"].primary_skill_key != row["source_skill"]

    assert results["a2_vs_a3"]["total"] == 22
    assert results["mastered_avoid"]["total"] == 26

    # Export blind materials to tmp_path and verify 1 pair per source skill & no method leakage
    key_data = export_step1_blind_materials(tmp_path, results, catalog)
    blind_text = (tmp_path / "b0_step1_blind_pairs.md").read_text(encoding="utf-8")
    ablation_text = (tmp_path / "b0_step1_cross_kind_ablation.md").read_text(encoding="utf-8")

    expected_primary_count = results["suite_26"]["diff_vs_control"]
    assert len(key_data["primary_pairs"]) == expected_primary_count
    assert len({p["source_skill"] for p in key_data["primary_pairs"]}) == expected_primary_count

    for leaked_term in ("Control_same_kind", "Emb_A3", "emb_same_kind", "control_same_kind", "emb_cross_kind"):
        assert leaked_term not in blind_text
        assert leaked_term not in ablation_text
