"""Validation check for the STACK-compatible dev exercise seed bank."""

from pathlib import Path
import re
import unittest

from server.src.modules.mathematics import validate_stack_equation


ROOT = Path(__file__).resolve().parents[5]
SEED_PATH = ROOT / "server" / "seeds" / "dev_exercises.sql"
_ROW_PATTERN = re.compile(r"\('([^']+)',\s*'([^']+)',\s*now\(\)\)")


class ExerciseBankValidationTests(unittest.TestCase):
    def test_dev_seed_exercises_pass_stack_allowlist_and_are_unique(self):
        sql = SEED_PATH.read_text(encoding="utf-8")
        rows = _ROW_PATTERN.findall(sql)
        self.assertEqual(len(rows), 45)
        seen_keys: set[str] = set()
        for key, equation in rows:
            with self.subTest(exercise=key):
                self.assertNotIn(key, seen_keys)
                seen_keys.add(key)
                validate_stack_equation(equation)
