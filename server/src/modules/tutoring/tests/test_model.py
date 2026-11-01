"""Tests for normalized tutoring request identity and saved exchange values."""

from dataclasses import FrozenInstanceError, fields, replace
from datetime import datetime, timedelta, timezone
import unittest
from uuid import UUID

from server.src.modules.tutoring.model import (
    MAX_BIGINT,
    TutoringContext,
    TutoringExchange,
    TutoringRequest,
)


KEY = UUID("304a8831-7811-4e51-a084-e875a3cdb249")


def request(**changes):
    values = dict(
        selected_step_id=42,
        question="Why is this wrong?",
        help_level="hint",
        expected_state_version=2,
        client_request_key=KEY,
    )
    values.update(changes)
    return TutoringRequest(**values)


class TutoringRequestTests(unittest.TestCase):
    def test_normalized_values_define_the_same_request(self):
        normalized = request(reasoning=None)
        supplied = request(
            question=" \nWhy is this wrong?\t",
            reasoning="\u2003 \n",
            client_request_key=str(KEY).upper(),
        )
        self.assertEqual(normalized, supplied)
        self.assertIsInstance(supplied.client_request_key, UUID)
        self.assertIsNone(supplied.reasoning)
        self.assertEqual(supplied.presentation, "standard")

    def test_internal_whitespace_unicode_and_version_remain_significant(self):
        original = request(question="Tại sao bước này sai?", reasoning="  em  trừ 6  ")
        self.assertEqual(original.reasoning, "em  trừ 6")
        self.assertNotEqual(original, replace(original, expected_state_version=3))
        self.assertNotEqual(original, replace(original, reasoning="em trừ 6"))
        self.assertNotEqual(original, replace(original, question="Tại sao  bước này sai?"))

    def test_text_bounds_count_unicode_code_points_after_trimming(self):
        accepted = request(question=" \n" + "ạ" * 2000 + " ", reasoning="ạ" * 2000)
        self.assertEqual(len(accepted.question), 2000)
        for changes in (
            {"question": "ạ" * 2001},
            {"reasoning": "ạ" * 2001},
            {"question": "\u2003\t\n"},
            {"question": None},
            {"question": 42},
            {"reasoning": 42},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                request(**changes)

    def test_original_selection_and_numeric_boundaries(self):
        original = request(selected_step_id=None, expected_state_version=0)
        self.assertIsNone(original.selected_step_id)
        boundary = request(
            selected_step_id=MAX_BIGINT,
            parent_exchange_id=MAX_BIGINT,
            expected_state_version=MAX_BIGINT,
        )
        self.assertEqual(boundary.expected_state_version, MAX_BIGINT)
        for field in ("selected_step_id", "parent_exchange_id", "expected_state_version"):
            invalid = [-1, True, False, "1", 1.0, MAX_BIGINT + 1]
            if field != "expected_state_version":
                invalid.append(0)
            else:
                invalid.append(None)
            for value in invalid:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    request(**{field: value})

    def test_explicit_help_and_presentation_permissions(self):
        for level in ("concept", "hint", "worked_step", "full_solution"):
            for presentation in ("standard", "simpler", "different_explanation"):
                self.assertEqual(request(help_level=level, presentation=presentation).help_level, level)
        for level in ("concept", "hint"):
            self.assertEqual(request(help_level=level, presentation="example").presentation, "example")
        for changes in (
            {"help_level": "answer"},
            {"help_level": None},
            {"presentation": "image"},
            {"presentation": None},
            {"help_level": "worked_step", "presentation": "example"},
            {"help_level": "full_solution", "presentation": "example"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                request(**changes)

    def test_invalid_keys_and_immutable_request(self):
        for key in ("", "not-a-uuid", None, True, 12345678901234567890123456789012):
            with self.subTest(key=key), self.assertRaises(ValueError):
                request(client_request_key=key)
        with self.assertRaises(FrozenInstanceError):
            request().question = "Changed"


class TutoringExchangeTests(unittest.TestCase):
    def test_database_row_reconstructs_its_request(self):
        now = datetime.now(timezone.utc)
        row = dict(
            id=80, attempt_id=34, client_request_key=KEY, selected_step_id=42,
            check_id=7, parent_exchange_id=None, attempt_state_version=2,
            context_manifest={}, question="Why is this wrong?", student_reasoning=None,
            help_level="hint", presentation="standard", status="pending",
            published_response=None, published_assistance=None,
            model_id="gemini-2.5-flash", prompt_version="a" * 64,
            policy_version="tutoring-v1", returned_model_version=None, usage=None,
            latency_ms=None, failure_code=None, created_at=now,
            expires_at=now + timedelta(seconds=120), finished_at=None, published_at=None,
        )
        exchange = TutoringExchange(**row)
        self.assertEqual({field.name for field in fields(TutoringExchange)}, set(row))
        self.assertEqual(exchange.request, request())
        self.assertEqual(exchange.created_at.utcoffset(), timedelta(0))
        with self.assertRaises(FrozenInstanceError):
            exchange.status = "published"

    def test_context_does_not_invent_checking_or_history_for_original(self):
        context = TutoringContext(request(selected_step_id=None), "2(x+3)=10", "2(x+3)=10")
        self.assertIsNone(context.selected_check)
        self.assertIsNone(context.previous_equation)
        self.assertIsNone(context.path_to_selected_valid)
        self.assertEqual(context.ancestor_exchanges, ())
        self.assertEqual(context.omitted_exchange_count, 0)


if __name__ == "__main__":
    unittest.main()
