import base64
import json

import httpx
import pytest

from server.src.modules.practice.authoring_ai import (
    CLASSIFY_TEMPERATURE,
    GENERATE_TEMPERATURE,
    MAX_OUTPUT_TOKENS,
    REFINE_MAX_OUTPUT_TOKENS,
    AuthoringAIError,
    ClassifiedExerciseCandidate,
    GeminiExerciseAuthoringProvider,
    GeneratedExerciseCandidate,
    _CLASSIFY_SYSTEM_INSTRUCTION,
    _GENERATE_SYSTEM_INSTRUCTION,
    _REFINE_SYSTEM_INSTRUCTION,
    _build_classify_user_content,
    _build_generate_user_content,
    _refine_json_schema,
)
from server.src.modules.practice.authoring_openai_compat import OpenAICompatAuthoringProvider
from server.src.modules.practice.batch_refine_model import BatchInterpretation
from server.src.modules.practice.model import SkillSummary
from server.src.modules.practice.service import PracticeService

SKILLS = (
    SkillSummary(1, "linear-equation-balance", "Giải phương trình bậc nhất"),
    SkillSummary(2, "polynomial-derivative", "Tính đạo hàm đa thức"),
)


@pytest.fixture(autouse=True)
def _clean_provider_env(monkeypatch):
    for key in (
        "AUTHORING_PROVIDER",
        "OPENAI_COMPAT_BASE_URL",
        "OPENAI_COMPAT_MODEL",
        "OPENAI_COMPAT_API_KEY",
        "OPENAI_COMPAT_BASIC_USER",
        "OPENAI_COMPAT_BASIC_PASSWORD",
    ):
        monkeypatch.delenv(key, raising=False)


def _completion_response(content: str, *, finish_reason: str = "stop", status_code: int = 200) -> httpx.Response:
    return httpx.Response(
        status_code,
        json={
            "id": "chatcmpl-test",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": finish_reason,
                }
            ],
        },
    )


def test_generate_exercise_success_and_schema_prompt():
    captured: list[tuple[httpx.Request, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured.append((request, body))
        return _completion_response(
            json.dumps(
                {
                    "equation_text": "2*x + 4 = 10",
                    "problem_kind": "equation",
                    "assume_pos": False,
                    "statement": "Giải phương trình sau.",
                    "primary_skill_key": "linear-equation-balance",
                    "difficulty_rank": 2,
                }
            )
        )

    provider = OpenAICompatAuthoringProvider(transport=httpx.MockTransport(handler))
    result = provider.generate_exercise("Tạo phương trình bậc nhất", SKILLS, feedback="Nhớ dùng dấu *")

    assert isinstance(result, GeneratedExerciseCandidate)
    assert result.equation_text == "2*x + 4 = 10"
    assert result.problem_kind == "equation"
    assert result.primary_skill_key == "linear-equation-balance"
    assert result.difficulty_rank == 2

    assert len(captured) == 1
    request, body = captured[0]
    assert request.method == "POST"
    assert str(request.url) == "http://127.0.0.1:1338/v1/chat/completions"
    assert body["model"] == "auto"
    assert body["temperature"] == GENERATE_TEMPERATURE
    assert body["max_tokens"] == MAX_OUTPUT_TOKENS
    assert body["response_format"] == {"type": "json_object"}
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert body["messages"][0]["content"].startswith(_GENERATE_SYSTEM_INSTRUCTION)
    assert json.dumps(GeneratedExerciseCandidate.model_json_schema(), ensure_ascii=False) in body["messages"][0]["content"]
    assert body["messages"][1]["content"].startswith(_build_generate_user_content(
        "Tạo phương trình bậc nhất", SKILLS, feedback="Nhớ dùng dấu *"
    ))


def test_classify_exercise_success_and_schema_prompt():
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured.append(body)
        return _completion_response(
            json.dumps(
                {
                    "problem_kind": "derivative",
                    "assume_pos": False,
                    "primary_skill_key": "polynomial-derivative",
                    "difficulty_rank": 3,
                }
            )
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatAuthoringProvider(client=client)
    result = provider.classify_exercise("x^3 + 2*x", "Tính đạo hàm", SKILLS)

    assert isinstance(result, ClassifiedExerciseCandidate)
    assert result.problem_kind == "derivative"
    assert result.primary_skill_key == "polynomial-derivative"
    assert result.difficulty_rank == 3

    body = captured[0]
    assert body["temperature"] == CLASSIFY_TEMPERATURE
    assert body["max_tokens"] == MAX_OUTPUT_TOKENS
    assert body["response_format"] == {"type": "json_object"}
    assert body["messages"][0]["content"].startswith(_CLASSIFY_SYSTEM_INSTRUCTION)
    assert json.dumps(ClassifiedExerciseCandidate.model_json_schema(), ensure_ascii=False) in body["messages"][0]["content"]
    assert body["messages"][1]["content"].startswith(_build_classify_user_content("x^3 + 2*x", "Tính đạo hàm", SKILLS))


def test_interpret_batch_refine_success_and_refined_schema_in_system_message():
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured.append(body)
        return _completion_response(
            json.dumps(
                {
                    "operations": [
                        {
                            "op": "regenerate",
                            "selector": {"type": "all"},
                            "target_difficulty": 1,
                            "hint": "Đơn giản hơn",
                        }
                    ]
                }
            )
        )

    provider = OpenAICompatAuthoringProvider(transport=httpx.MockTransport(handler))
    result = provider.interpret_batch_refine('{"instruction": "hạ độ khó xuống 1"}')

    assert isinstance(result, BatchInterpretation)
    assert len(result.operations) == 1
    assert result.operations[0].op == "regenerate"
    assert result.operations[0].target_difficulty == 1

    body = captured[0]
    assert body["temperature"] == CLASSIFY_TEMPERATURE
    assert body["max_tokens"] == REFINE_MAX_OUTPUT_TOKENS
    assert body["response_format"] == {"type": "json_object"}
    assert body["messages"][0]["content"].startswith(_REFINE_SYSTEM_INSTRUCTION)
    expected_schema = json.dumps(_refine_json_schema(BatchInterpretation.model_json_schema()), ensure_ascii=False)
    assert expected_schema in body["messages"][0]["content"]
    assert body["messages"][1]["content"].startswith('{"instruction": "hạ độ khó xuống 1"}')


@pytest.mark.parametrize(
    "content",
    [
        '```json\n{"problem_kind": "equation", "assume_pos": false, "primary_skill_key": null, "difficulty_rank": 1}\n```',
        '  ```\n{"problem_kind": "equation", "assume_pos": false, "primary_skill_key": null, "difficulty_rank": 1}\n```  ',
    ],
)
def test_fenced_json_is_accepted(content: str):
    provider = OpenAICompatAuthoringProvider(
        transport=httpx.MockTransport(lambda _req: _completion_response(content))
    )
    result = provider.classify_exercise("2*x = 4", None, SKILLS)
    assert result.problem_kind == "equation"
    assert result.difficulty_rank == 1


@pytest.mark.parametrize(
    "response",
    [
        _completion_response("not valid json"),
        _completion_response('{"problem_kind": "equation", "problem_kind": "factor", "difficulty_rank": 1}'),
        _completion_response('{"problem_kind": "equation"}'),
        httpx.Response(200, text="not json at all"),
    ],
)
def test_malformed_json_maps_to_malformed(response: httpx.Response):
    provider = OpenAICompatAuthoringProvider(transport=httpx.MockTransport(lambda _req: response))
    with pytest.raises(AuthoringAIError) as exc_info:
        provider.classify_exercise("2*x = 4", None, SKILLS)
    assert exc_info.value.code == "malformed"


def test_extra_field_rejected_as_malformed():
    content = json.dumps(
        {
            "equation_text": "2*x = 4",
            "problem_kind": "equation",
            "assume_pos": False,
            "statement": None,
            "primary_skill_key": None,
            "difficulty_rank": 1,
            "unexpected": "nope",
        }
    )
    provider = OpenAICompatAuthoringProvider(
        transport=httpx.MockTransport(lambda _req: _completion_response(content))
    )
    with pytest.raises(AuthoringAIError) as exc_info:
        provider.generate_exercise("Tạo bài", SKILLS)
    assert exc_info.value.code == "malformed"


@pytest.mark.parametrize(
    ("status_code", "expected_code"),
    [
        (401, "access"),
        (403, "access"),
        (404, "access"),
        (429, "quota"),
        (408, "timeout"),
        (504, "timeout"),
        (500, "provider_error"),
    ],
)
def test_http_error_status_mapping_without_leaking_secrets(monkeypatch, status_code: int, expected_code: str):
    secret = "sk-super-secret-do-not-leak"
    monkeypatch.setenv("OPENAI_COMPAT_API_KEY", secret)
    provider = OpenAICompatAuthoringProvider(
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(status_code, json={"error": {"message": f"bad {secret}"}})
        )
    )
    with pytest.raises(AuthoringAIError) as exc_info:
        provider.classify_exercise("2*x = 4", None, SKILLS)
    assert exc_info.value.code == expected_code
    assert secret not in str(exc_info.value)


def test_timeout_maps_to_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    provider = OpenAICompatAuthoringProvider(transport=httpx.MockTransport(handler))
    with pytest.raises(AuthoringAIError) as exc_info:
        provider.generate_exercise("Tạo bài", SKILLS)
    assert exc_info.value.code == "timeout"


def test_finish_reason_length_maps_to_truncated():
    provider = OpenAICompatAuthoringProvider(
        transport=httpx.MockTransport(lambda _req: _completion_response('{"equation_text": "2*x', finish_reason="length"))
    )
    with pytest.raises(AuthoringAIError) as exc_info:
        provider.generate_exercise("Tạo bài", SKILLS)
    assert exc_info.value.code == "truncated"


def test_finish_reason_content_filter_maps_to_blocked():
    provider = OpenAICompatAuthoringProvider(
        transport=httpx.MockTransport(lambda _req: _completion_response("", finish_reason="content_filter"))
    )
    with pytest.raises(AuthoringAIError) as exc_info:
        provider.generate_exercise("Tạo bài", SKILLS)
    assert exc_info.value.code == "blocked"


def test_empty_content_maps_to_empty():
    provider = OpenAICompatAuthoringProvider(
        transport=httpx.MockTransport(lambda _req: _completion_response("   "))
    )
    with pytest.raises(AuthoringAIError) as exc_info:
        provider.generate_exercise("Tạo bài", SKILLS)
    assert exc_info.value.code == "empty"


@pytest.mark.parametrize(
    ("env_name", "env_value"),
    [
        ("OPENAI_COMPAT_BASE_URL", ""),
        ("OPENAI_COMPAT_MODEL", "   "),
    ],
)
def test_missing_base_url_or_model_maps_to_configuration(monkeypatch, env_name: str, env_value: str):
    monkeypatch.setenv(env_name, env_value)
    provider = OpenAICompatAuthoringProvider(
        transport=httpx.MockTransport(lambda _req: _completion_response("{}"))
    )
    with pytest.raises(AuthoringAIError) as exc_info:
        provider.classify_exercise("2*x = 4", None, SKILLS)
    assert exc_info.value.code == "configuration"


def test_auth_header_bearer(monkeypatch):
    seen_headers: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers)
        return _completion_response(
            json.dumps({"problem_kind": "equation", "assume_pos": False, "primary_skill_key": None, "difficulty_rank": 1})
        )

    monkeypatch.setenv("OPENAI_COMPAT_BASE_URL", "http://proxy.local:8080/")
    monkeypatch.setenv("OPENAI_COMPAT_MODEL", "gpt-test")
    monkeypatch.setenv("OPENAI_COMPAT_API_KEY", "token-123")

    provider = OpenAICompatAuthoringProvider(transport=httpx.MockTransport(handler))
    provider.classify_exercise("2*x = 4", None, SKILLS)

    assert seen_headers[0]["authorization"] == "Bearer token-123"


def test_auth_header_basic(monkeypatch):
    seen_headers: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers)
        return _completion_response(
            json.dumps({"problem_kind": "equation", "assume_pos": False, "primary_skill_key": None, "difficulty_rank": 1})
        )

    monkeypatch.setenv("OPENAI_COMPAT_BASIC_USER", "teacher")
    monkeypatch.setenv("OPENAI_COMPAT_BASIC_PASSWORD", "pw-456")

    provider = OpenAICompatAuthoringProvider(transport=httpx.MockTransport(handler))
    provider.classify_exercise("2*x = 4", None, SKILLS)

    expected = base64.b64encode(b"teacher:pw-456").decode("ascii")
    assert seen_headers[0]["authorization"] == f"Basic {expected}"


def test_auth_header_none():
    seen_headers: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers)
        return _completion_response(
            json.dumps({"problem_kind": "equation", "assume_pos": False, "primary_skill_key": None, "difficulty_rank": 1})
        )

    provider = OpenAICompatAuthoringProvider(transport=httpx.MockTransport(handler))
    provider.classify_exercise("2*x = 4", None, SKILLS)

    assert "authorization" not in seen_headers[0]


def test_service_default_authoring_provider_factory(monkeypatch):
    default_service = PracticeService(repository=object())
    assert isinstance(default_service.authoring_provider, GeminiExerciseAuthoringProvider)

    monkeypatch.setenv("AUTHORING_PROVIDER", "openai_compat")
    compat_service = PracticeService(repository=object())
    assert isinstance(compat_service.authoring_provider, OpenAICompatAuthoringProvider)


def test_base_url_with_v1_suffix_is_not_doubled():
    assert OpenAICompatAuthoringProvider(base_url="http://127.0.0.1:1338/v1/")._resolve_base_url() == "http://127.0.0.1:1338"


def test_json_mode_can_be_disabled(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPAT_JSON_MODE", "0")
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"problem_kind":"equation","difficulty_rank":1}'}, "finish_reason": "stop"}]})

    provider = OpenAICompatAuthoringProvider(transport=httpx.MockTransport(handler))
    provider.classify_exercise("x+1=2", None, [])
    assert "response_format" not in bodies[0]
