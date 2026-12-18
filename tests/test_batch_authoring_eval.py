"""Unit tests for the live batch-authoring evaluation harness (no live network)."""

import json
from pathlib import Path
from unittest.mock import patch

import httpx

from evaluation.batch_authoring import refine as eval_refine
from evaluation.batch_authoring import run as eval_run
from server.src.modules.mathematics import StackSolve
from server.src.modules.practice.authoring_openai_compat import OpenAICompatAuthoringProvider


def _chat_response(content: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-eval",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
        },
    )


def test_live_generation_tracks_metrics_and_redacts_secrets(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("AUTHORING_PROVIDER", "openai_compat")
    monkeypatch.setenv("OPENAI_COMPAT_BASE_URL", "http://user:supersecret@127.0.0.1:1338")
    monkeypatch.setenv("OPENAI_COMPAT_API_KEY", "sk-secret-value-never-log")
    monkeypatch.setenv("OPENAI_COMPAT_MODEL", "auto")
    monkeypatch.setenv("STACK_API_URL", "http://127.0.0.1:3080/grade")

    # 3 generation cases:
    # 1) rank-anchored (linear-equation-balance, rank 1): attempt 0 malformed text -> internal retry succeeds!
    # 2) anchored-prime-factorization (prime_factor, rank 1): valid integer "48"
    # 3) anchored-product-rule (derivative, rank 3): returns rank 1 expression twice -> difficulty_mismatch
    responses = iter(
        [
            "not json at all",
            json.dumps(
                {
                    "equation_text": "x + 14 = 29",
                    "problem_kind": "equation",
                    "assume_pos": False,
                    "statement": "Giải phương trình.",
                    "primary_skill_key": "linear-equation-balance",
                    "difficulty_rank": 1,
                }
            ),
            json.dumps(
                {
                    "equation_text": "48",
                    "problem_kind": "prime_factor",
                    "assume_pos": False,
                    "statement": "Phân tích 48 thành thừa số nguyên tố.",
                    "primary_skill_key": "prime-factorization",
                    "difficulty_rank": 1,
                }
            ),
            # Case 3 attempt 0 and retry 1: both malformed so we verify malformed_count increments
            "still not json",
            "also not json",
            "again not json",
            "fourth not json",
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return _chat_response(next(responses))

    provider = eval_run.InstrumentedOpenAICompatProvider(
        max_concurrent_calls=1,
        request_budget_seconds=120.0,
        timeout_seconds=30.0,
        transport=httpx.MockTransport(handler),
    )

    def fake_real_stack(text, **kwargs):
        return StackSolve("ok", solution="x=15")

    output_path = tmp_path / "live_results.json"
    with (
        patch("evaluation.batch_authoring.run._make_live_provider", return_value=provider),
        patch("server.src.modules.practice.service.solve_stack_equation", side_effect=fake_real_stack),
    ):
        rc = eval_run.main(
            [
                "--mode",
                "live",
                "--output",
                str(output_path),
                "--max-generation-cases",
                "3",
                "--max-refine-cases",
                "0",
            ]
        )

    assert rc == 1  # one case failed
    raw_text = output_path.read_text(encoding="utf-8")
    assert "supersecret" not in raw_text
    assert "sk-secret-value-never-log" not in raw_text

    data = json.loads(raw_text)
    assert data["mode"] == "live_openai_compat_real_stack"
    assert data["config"]["max_concurrent_calls"] == 1
    assert data["config"]["provider_base_url"] == "http://127.0.0.1:1338"

    summary = data["summary"]
    assert summary["cases_run"] == 3
    assert summary["passed"] == 2
    assert summary["failed"] == 1
    assert summary["malformed_count"] == 2  # 2 provider calls raised malformed on case 3
    assert summary["malformed_internal_retries"] == 3  # 1 on case 1 + 2 on case 3
    assert summary["stack_checks"] == 2
    assert summary["stack_accepted"] == 2
    assert summary["avg_latency_ms"] >= 0
    assert summary["failure_reasons"]["candidate_schema"] == 1

    diff = summary["difficulty_accuracy"]
    assert diff["ready_rows"] == 2
    assert diff["final_rank_matches_target"] == 2
    assert diff["anchored_ready_rows"] == 2
    assert diff["anchored_matches_target"] == 2


def test_live_refine_tracks_difficulty_mode_and_catches_provider_errors():
    # Case 1 (absolute-level-1): emits difficulty_mode=set, value=1 -> generates x+19=40
    # Case 2 (replace-advanced-group): malformed error on interpret -> caught cleanly, doesn't crash
    # Case 3 (follow-up-relative): emits difficulty_mode=shift, value=-1 -> generates 2*(x+11)=30
    responses = iter(
        [
            # Case 1 interpret
            json.dumps(
                {
                    "operations": [
                        {
                            "op": "regenerate",
                            "selector": {"type": "all"},
                            "difficulty_mode": "set",
                            "difficulty_value": 1,
                            "hint": "Mức 1",
                        }
                    ]
                }
            ),
            # Case 1 generate
            json.dumps(
                {
                    "equation_text": "x + 19 = 40",
                    "problem_kind": "equation",
                    "assume_pos": False,
                    "statement": "Giải phương trình.",
                    "primary_skill_key": "linear-equation-balance",
                    "difficulty_rank": 1,
                }
            ),
            # Case 2 interpret (2 attempts -> malformed)
            "broken json",
            "still broken json",
            # Case 3 interpret (shift -1)
            json.dumps(
                {
                    "operations": [
                        {
                            "op": "regenerate",
                            "selector": {"type": "all"},
                            "difficulty_mode": "shift",
                            "difficulty_value": -1,
                            "hint": "Giảm một mức",
                        }
                    ]
                }
            ),
            # Case 3 generate (rank 2 distribution)
            json.dumps(
                {
                    "equation_text": "2*(x + 11) = 30",
                    "problem_kind": "equation",
                    "assume_pos": False,
                    "statement": "Giải phương trình.",
                    "primary_skill_key": "linear-equation-distribution",
                    "difficulty_rank": 2,
                }
            ),
        ]
    )

    provider = eval_run.InstrumentedOpenAICompatProvider(
        base_url="http://127.0.0.1:1338",
        model_id="auto",
        max_concurrent_calls=1,
        request_budget_seconds=120.0,
        timeout_seconds=30.0,
        transport=httpx.MockTransport(lambda req: _chat_response(next(responses))),
    )
    assert isinstance(provider, OpenAICompatAuthoringProvider)

    catalog = eval_run.fixture_catalog()
    with patch(
        "server.src.modules.practice.service.solve_stack_equation",
        side_effect=lambda text, **kwargs: StackSolve("ok", solution="ok"),
    ):
        report = eval_refine.evaluate_refine_live(catalog, provider)

    assert report["status"] == "completed"
    assert report["cases"] == 3  # skips reject-invented-alias (expect_error)
    assert report["passed"] == 2
    assert report["difficulty_mode_correct"] == 2
    assert report["malformed_count"] == 1
    assert report["avg_latency_ms"] >= 0

    by_id = {sample["id"]: sample for sample in report["samples"]}
    assert by_id["absolute-level-1"]["passed"] is True
    assert by_id["absolute-level-1"]["difficulty_mode_correct"] is True
    assert by_id["replace-advanced-group"]["passed"] is False
    assert by_id["replace-advanced-group"]["interpretation_error"] == "provider_malformed"
    assert by_id["follow-up-relative"]["passed"] is True
    assert by_id["follow-up-relative"]["difficulty_mode_correct"] is True


def test_counting_transport_preserves_open_stream_for_httpx_client():
    closed = {"count": 0}

    class _StreamingInner(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            class _Stream(httpx.SyncByteStream):
                def __iter__(self):
                    if closed["count"]:
                        raise RuntimeError("transport closed before stream read")
                    yield b'{"ok": true}'

            return httpx.Response(200, stream=_Stream())

        def close(self) -> None:
            closed["count"] += 1

    transport = eval_run._CountingTransport(_StreamingInner())
    with httpx.Client(transport=transport) as client:
        r1 = client.get("http://127.0.0.1:1338/test")
        assert r1.json() == {"ok": True}
    with httpx.Client(transport=transport) as client:
        r2 = client.get("http://127.0.0.1:1338/test")
        assert r2.json() == {"ok": True}
    assert transport.requests == 2
    assert closed["count"] == 0

    default_transport = eval_run._CountingTransport()
    assert isinstance(default_transport._inner, httpx.HTTPTransport)
    default_transport.close_underlying()

