"""Unit tests for synchronous STACK REST adapter (stack_v1)."""

import json
import os
import unittest
from unittest.mock import patch

import httpx

from server.src.modules.mathematics import stack_v1


def _stack_payload(notes: list[str], *, isgradable: bool = True, prts: dict | None = None):
    return {
        "isgradable": isgradable,
        "prtresults": {"prt1": {"prtanswernotes": notes, "errors": [], "fverrors": []}}
        if isgradable
        else [],
        "prts": prts or {},
    }


class StackV1Tests(unittest.TestCase):
    def setUp(self) -> None:
        self._env = patch.dict(os.environ, {"STACK_API_URL": "http://stack.test/grade"})
        self._env.start()
        self.addCleanup(self._env.stop)

    def _mock_client(self, handler):
        real_client = httpx.Client
        return patch.object(
            stack_v1.httpx,
            "Client",
            side_effect=lambda **kwargs: real_client(
                transport=httpx.MockTransport(handler), **kwargs
            ),
        )

    def test_check_stack_step_valid_continue_and_terminal(self):
        def handler(_request):
            return httpx.Response(200, json=_stack_payload(["chain-valid", "continue-working"]))

        with self._mock_client(handler):
            res = stack_v1.check_stack_step("x^2 - 2 = 0", [], "x^2 = 2")
        self.assertEqual(res.status, "valid")
        self.assertFalse(res.terminal)

        def terminal_handler(_request):
            return httpx.Response(200, json=_stack_payload(["chain-valid", "final-answer"]))

        with self._mock_client(terminal_handler):
            res = stack_v1.check_stack_step(
                "x^2 - 2 = 0", ["x^2 = 2"], "x = sqrt(2) or x = -sqrt(2)"
            )
        self.assertEqual(res.status, "valid")
        self.assertTrue(res.terminal)

    def test_check_stack_step_invalid_and_unsupported(self):
        def handler(_request):
            return httpx.Response(200, json=_stack_payload(["chain-invalid"]))

        with self._mock_client(handler):
            res = stack_v1.check_stack_step("x^2 - 2 = 0", [], "x = 2")
        self.assertEqual(res.status, "invalid")
        self.assertFalse(res.terminal)

        # Learner cost / forbidden identifiers return unsupported without calling STACK.
        for bad in ("x = %pi", "x^100 = 1", "x = 1!", "x = (x^2)^6", "x = 1\ny = 2"):
            with self.subTest(bad=bad):
                res = stack_v1.check_stack_step("x^2 - 2 = 0", [], bad)
                self.assertEqual(res.status, "unsupported")

    def test_equivalence_input_allows_fourteen_steps_plus_the_problem(self):
        def handler(request):
            self.assertEqual(len(json.loads(request.content)["answers"]["ans1"].splitlines()), 15)
            return httpx.Response(200, json=_stack_payload(["chain-valid", "final-answer"]))

        with self._mock_client(handler) as client:
            at_limit = stack_v1.check_stack_step("x+1=3", ["x+1=3"] * 13, "x=2")
            self.assertEqual(at_limit, stack_v1.StackCheck("valid", terminal=True))
            client.reset_mock()

            for kind, problem in (
                ("equation", "x+1=3"), ("evaluate", "1/2+1/3"), ("expand", "(x+1)^2"),
                ("factor", "x^2-4"), ("prime_factor", "360"),
            ):
                with self.subTest(kind=kind):
                    result = stack_v1.check_stack_step(problem, [problem] * 14, problem, kind=kind)
                    self.assertEqual(result.status, "unsupported")
                    self.assertFalse(result.terminal)
                    self.assertIn("14 bước", result.feedback)
            client.assert_not_called()

    def test_final_answer_input_can_grade_after_fourteen_submissions(self):
        def handler(request):
            self.assertEqual(json.loads(request.content)["answers"]["ans1"], "2*x")
            return httpx.Response(200, json=_stack_payload(["chain-valid", "final-answer"]))

        with self._mock_client(handler):
            result = stack_v1.check_stack_step("x^2", ["x^2"] * 14, "2*x", kind="derivative")
        self.assertEqual(result, stack_v1.StackCheck("valid", terminal=True))

    def test_check_stack_step_technical_error_on_timeout_or_bad_payload(self):
        def timeout_handler(_request):
            raise httpx.ReadTimeout("timed out")

        with self._mock_client(timeout_handler):
            with self.assertRaises(stack_v1.StackTechnicalError):
                stack_v1.check_stack_step("x^2 - 2 = 0", [], "x^2 = 2")

        def malformed_handler(_request):
            return httpx.Response(200, json={"unexpected": True})

        with self._mock_client(malformed_handler):
            with self.assertRaises(stack_v1.StackTechnicalError):
                stack_v1.check_stack_step("x^2 - 2 = 0", [], "x^2 = 2")

    def test_solve_stack_equation_preview(self):
        def ok_handler(_request):
            return httpx.Response(
                200,
                json=_stack_payload(
                    ["chain-valid", "continue-working"],
                    prts={"prt1": "SOL=[x = -sqrt(2), x = sqrt(2)]@@"},
                ),
            )

        with self._mock_client(ok_handler):
            solved = stack_v1.solve_stack_equation("x^2 - 2 = 0")
        self.assertEqual(solved.status, "ok")
        self.assertEqual(solved.solution, "[x = -sqrt(2), x = sqrt(2)]")

        def empty_handler(_request):
            return httpx.Response(
                200,
                json=_stack_payload(
                    ["chain-valid", "continue-working"],
                    prts={"prt1": "SOL=emptyset@@"},
                ),
            )

        with self._mock_client(empty_handler):
            solved = stack_v1.solve_stack_equation("x^2 + 1 = 0")
        self.assertEqual(solved.status, "no_real_solution")
        self.assertEqual(solved.reason, "no_real_solution")

        def identity_handler(_request):
            return httpx.Response(
                200,
                json=_stack_payload(
                    ["chain-valid", "continue-working"],
                    prts={"prt1": "SOL=universalset@@"},
                ),
            )

        with self._mock_client(identity_handler):
            solved = stack_v1.solve_stack_equation("x + 1 = x + 1")
        self.assertEqual(solved.status, "invalid")
        self.assertEqual(solved.reason, "identity")

    def test_problem_kinds_question_definition_and_solve(self):
        # prime_factor allows exponent up to 20 and formats ifactors output
        self.assertIn("mcdt_pf", stack_v1._question_definition("360", kind="prime_factor"))
        self.assertIn("assume_pos", stack_v1._question_definition("c^2=25", assume_pos=True))
        self.assertIn("EqualComAss", stack_v1._question_definition("1/2+1/3", kind="evaluate"))
        self.assertIn("Expanded", stack_v1._question_definition("(x+1)^2", kind="expand"))
        self.assertIn("FacForm", stack_v1._question_definition("x^2-4", kind="factor"))

        def prime_step_handler(_request):
            return httpx.Response(200, json=_stack_payload(["chain-valid", "final-answer"]))

        with self._mock_client(prime_step_handler):
            res = stack_v1.check_stack_step("524288", [], "2^19", kind="prime_factor")
        self.assertEqual(res.status, "valid")
        self.assertTrue(res.terminal)

        # Learner cannot write 360 = ... or introduce new variables
        self.assertEqual(
            stack_v1.check_stack_step("360", [], "360 = 2^3*3^2*5", kind="prime_factor").status,
            "unsupported",
        )
        self.assertEqual(
            stack_v1.check_stack_step("x^2 - 4", [], "x^2 - y^2", kind="factor").status,
            "unsupported",
        )

        def prime_solve_handler(_request):
            return httpx.Response(
                200,
                json=_stack_payload(
                    ["chain-valid", "continue-working"],
                    prts={"prt1": "SOL=[[2, 3], [3, 2], [5, 1]]@@"},
                ),
            )

        with self._mock_client(prime_solve_handler):
            solved = stack_v1.solve_stack_equation("360", kind="prime_factor")
        self.assertEqual(solved.status, "ok")
        self.assertEqual(solved.solution, "2^3 * 3^2 * 5")

    def test_normalize_student_line(self):
        self.assertEqual(stack_v1._normalize_student_line("gcd (24,12)"), "gcd(24,12)")
        self.assertEqual(
            stack_v1._normalize_student_line("u_1+d=5 and 3d=9"),
            "u_1+d=5 and 3*d=9",
        )
        self.assertEqual(
            stack_v1._normalize_student_line("u_1+2.5d=9"),
            "u_1+(5/2)*d=9",
        )
        self.assertEqual(
            stack_v1._normalize_student_line("C (10,3)", kind="evaluate"),
            "binomial(10,3)",
        )

    def test_phase2_question_definition_and_learner_cost(self):
        self.assertIn("mcdt_ok_rad", stack_v1._question_definition("sqrt(8)", kind="evaluate"))
        self.assertIn("binomial(10,3)", stack_v1._question_definition("C(10,3)", kind="evaluate"))
        q_log = stack_v1._question_definition("lg(x) = 2", solve=True)
        self.assertIn("radcan(solve(", q_log)
        self.assertIn("log(10)", q_log)

        # Factorial cost guard: <= 20 allowed in evaluate, > 20 or nested rejected
        stack_v1._check_learner_cost("5! + 20!", "5!", kind="evaluate")
        for bad in ("21!", "(5!)!", "x!"):
            with self.assertRaises(stack_v1.StackStudentInputError):
                stack_v1._check_learner_cost(bad, "5!", kind="evaluate")
        with self.assertRaises(stack_v1.StackStudentInputError):
            stack_v1._check_learner_cost("x = 5!", "x = 1", kind="equation")

        # Variable exponent cost guard in equation: 2^x and 3^(2*x-1) allowed, 2^(2^x) rejected
        stack_v1._check_learner_cost("3^(2*x-1) = 27", "2^x = 8", kind="equation")
        with self.assertRaises(stack_v1.StackStudentInputError):
            stack_v1._check_learner_cost("2^(2^x) = 8", "2^x = 8", kind="equation")

    def test_algebraic_kinds_question_definition_and_solve(self):
        q_diff = stack_v1._question_definition("x^2*sin(x)", kind="derivative", solve=True)
        self.assertIn("type: algebraic", q_diff)
        self.assertIn("answertest: Diff", q_diff)
        q_int = stack_v1._question_definition("x^2", kind="integral", solve=True)
        self.assertIn("answertest: Int", q_int)
        self.assertIn("integrate(x^2,mcdt_v)", q_int)
        q_vec = stack_v1._question_definition("[1,2]+[3,4]", kind="vector")
        self.assertIn("answertest: EqualComAss", q_vec)
        q_set = stack_v1._question_definition("union({1,2},{2,3})", kind="set")
        self.assertIn("answertest: Sets", q_set)

        def solve_handler(_request):
            return httpx.Response(
                200,
                json=_stack_payload(
                    ["chain-invalid"],
                    prts={"prt1": "SOL=x^3/3+c@@"},
                ),
            )

        with self._mock_client(solve_handler):
            solved = stack_v1.solve_stack_equation("x^2", kind="integral")
        self.assertEqual(solved.status, "ok")
        self.assertEqual(solved.solution, "x^3/3+c")

    def test_is_trivially_already_solved(self):
        self.assertTrue(stack_v1.is_trivially_already_solved("x=4", kind="equation"))
        self.assertTrue(stack_v1.is_trivially_already_solved("x >= -3/2", kind="equation"))
        self.assertTrue(stack_v1.is_trivially_already_solved("4 = x", kind="equation"))
        self.assertTrue(stack_v1.is_trivially_already_solved("x=1 or x=2", kind="equation"))
        self.assertFalse(stack_v1.is_trivially_already_solved("3*x=9", kind="equation"))
        self.assertFalse(stack_v1.is_trivially_already_solved("2*(x+3)=10", kind="equation"))
        self.assertFalse(stack_v1.is_trivially_already_solved("x^2=4", kind="equation"))

        self.assertTrue(stack_v1.is_trivially_already_solved("5/6", kind="evaluate"))
        self.assertFalse(stack_v1.is_trivially_already_solved("1/2 + 1/3", kind="evaluate"))

        self.assertTrue(stack_v1.is_trivially_already_solved("2^3*3^2*5", kind="prime_factor"))
        self.assertTrue(stack_v1.is_trivially_already_solved("7", kind="prime_factor"))
        self.assertFalse(stack_v1.is_trivially_already_solved("360", kind="prime_factor"))
        self.assertFalse(stack_v1.is_trivially_already_solved("6*60", kind="prime_factor"))
