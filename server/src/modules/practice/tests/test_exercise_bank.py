"""Validation check for the STACK-compatible dev exercise seed bank."""

from collections import Counter
from pathlib import Path
import re
import unittest

from server.src.modules.mathematics import PROBLEM_KINDS, validate_stack_equation


ROOT = Path(__file__).resolve().parents[5]
SEED_PATH = ROOT / "server" / "seeds" / "dev_exercises.sql"
_ROW_PATTERN = re.compile(r"\('([^']+)',\s*'([^']+)',\s*now\(\)\)")
_TYPED_ROW_PATTERN = re.compile(
    r"\('([^']+)',\s*'([^']+)',\s*'([^']+)',\s*(true|false),\s*(?:'[^']*'|null),\s*now\(\)\)"
)


class ExerciseBankValidationTests(unittest.TestCase):
    def test_dev_seed_exercises_pass_stack_allowlist_and_are_unique(self):
        sql = SEED_PATH.read_text(encoding="utf-8")
        rows = _ROW_PATTERN.findall(sql)
        typed_rows = _TYPED_ROW_PATTERN.findall(sql)
        counts = Counter(kind for _, _, kind, _ in typed_rows)
        counts["equation"] += len(rows)
        self.assertEqual(set(counts), set(PROBLEM_KINDS))
        for kind in PROBLEM_KINDS:
            with self.subTest(kind=kind):
                self.assertGreaterEqual(counts[kind], 10)
        seen_keys: set[str] = set()
        for key, equation in rows:
            with self.subTest(exercise=key):
                self.assertNotIn(key, seen_keys)
                seen_keys.add(key)
                validate_stack_equation(equation)
        for key, equation, kind, assume_pos_str in typed_rows:
            with self.subTest(exercise=key, kind=kind):
                self.assertNotIn(key, seen_keys)
                seen_keys.add(key)
                validate_stack_equation(
                    equation, kind=kind, assume_pos=(assume_pos_str == "true")
                )
