import pytest
from pydantic import ValidationError

from server.src.modules.practice.batch_model import PlanBatchRequest
from server.src.modules.practice.batch_privacy import redact, redact_chat

IDENTITIES = {"an.nguyen@student.example": "HS-001", "mai.tran@student.example": "HS-002"}
STUDENTS = {24: "HS-001", 25: "HS-002"}


@pytest.mark.parametrize("text", ["nguyễn văn an", "NGUYỄN VĂN AN", "Nguyễn Văn An", "an nguyen"])
def test_names_are_redacted_regardless_of_case_and_accents(text):
    cleaned = redact(text, IDENTITIES)
    assert cleaned == "HS-001"


@pytest.mark.parametrize("text", ["cho em an bài dễ", "Cho em AN bài dễ", "cho học sinh an bài dễ", "cua an"])
def test_chat_first_names_after_honorific_are_redacted_regardless_of_case(text):
    cleaned = redact_chat(text, IDENTITIES, STUDENTS, {})
    assert "HS-001" in cleaned and not any(word.lower() == "an" for word in cleaned.split())


def test_chat_keeps_unrelated_words_after_honorific():
    assert redact_chat("cho em bài dễ hơn", IDENTITIES, STUDENTS, {}) == "cho em bài dễ hơn"


def test_labelled_name_with_alias_first_does_not_pass_following_names():
    cleaned = redact("tên học sinh: HS-001 và Lê Văn Hùng", IDENTITIES)
    assert "Hùng" not in cleaned and "Lê" not in cleaned
    assert redact("tên học sinh: HS-001 cần dễ hơn", IDENTITIES) == "HS-001 cần dễ hơn"


def test_plan_request_caps_student_ids():
    assert PlanBatchRequest(student_ids=[str(i) for i in range(1, 101)]).student_ids
    with pytest.raises(ValidationError):
        PlanBatchRequest(student_ids=[str(i) for i in range(1, 102)])
