"""The teacher-equation allowlist is the trust boundary in front of STACK/Maxima."""

import unittest

from server.src.modules.mathematics import stack_v1
from server.src.modules.mathematics.stack_v1 import (
    StackConfigurationError,
    validate_stack_equation,
)

SUPPORTED = [
    "x^2-4*x+1=0",
    "x^2/(x-1)=1/(x-1)",
    "abs(x-1)=3",
    "-2*x>4",
    "x^2-5*x+6<0",
    "x+y=3 and x-y=1",
    "x^2-5*x+6=0",
    "x^2 - 5*x + 6 = 0",
    "x^2+x+1=0",
    "-x^2+1000*x-250000=0",
    "x^2+6*x+9=0",
    "x^2<=0.5*x",
    "sqrt(2)*x=4",
    "(x-2)^2*(x+1)>=0",
    "x^2=1 or x^2=4",
    "pi*x=1",
    "z=1",
    "X=1",
    "c^2=3^2+4^2",
    "u_1+4*d=14 and u_1+d=5",
]

REJECTED = [
    ('system("ls")=1', "'\"'"),
    ("system(1)=1", "'system'"),
    ("x:1", "':'"),
    ("x=1;y=2", "';'"),
    ("x=1$", "'$'"),
    ("x=?", "'?'"),
    ("ev(x)=1", "'ev'"),
    ("x=%i", "'%'"),
    ("x=1'", "\"'\""),
    ('x="a"', "'\"'"),
    ("x=\\1", "'\\\\'"),
    ("x=1\ny=2", "'\\n'"),
    ("x=1\r", "'\\r'"),
    ("x\t=1", "'\\t'"),
    ("[x]=1", "'['"),
    ("x=1]", "']'"),
    ("x,y=1", "','"),
    ("x=1!", "'!'"),
    ("x=1#", "'#'"),
    ("x=1\x00", "\\x00"),
    ("x=١", "not allowed"),
    ("x\xa0=1", "not allowed"),
    ("nounand=1", "nounand"),
    ("x nounand y=1", "nounand"),
    ("xy=1", "'xy'"),
    ("e=1", "variable"),
    ("i=x", "'i'"),
    ("log(x)=2", "logbase"),
    ("sin(x)=0", "'sin'"),
    ("x=" + "1" * 7, "6 digits"),
    ("x=1." + "1" * 7, "6 digits"),
    ("x=1.", "not allowed"),
    ("x=.5", "not allowed"),
    ("x+" * 100 + "1=0", "longer than"),
    ("2^2^2^2=x", "Chained"),
    ("x^2^3=1", "Chained"),
    ("x^100=1", "exponent"),
    ("x^11=1", "exponent"),
    ("x^(2)=1", "exponent"),
    ("x^-1=1", "exponent"),
    ("x^2.5=1", "exponent"),
    ("x^=1", "exponent"),
    ("((((((x^2)^2)^2)^2)^2)^2)^2=1", "too many powers"),
    ("(x+1=0", "outside parentheses"),
    ("x+1=(0", "balanced"),
    ("x+1)=0", "balanced"),
    ("(x=1)", "outside parentheses"),
    ("2x=4", "*"),
    ("x2=4", "'x2'"),
    ("x(x+1)=0", "*"),
    ("(x+1)(x-1)=0", "*"),
    ("2(x+1)=0", "*"),
    ("x y=1", "*"),
    ("3 4=x", "*"),
    ("(x)2=1", "*"),
    ("xsqrt(2)=1", "'xsqrt'"),
    ("x*sqrt 2=1", "followed by ("),
    ("abs x=1", "followed by ("),
    ("sqrt(x+2)=x", "Square roots"),
    ("sqrt(abs(x))=1", "Square roots"),
    ("x=sqrt(x)", "Square roots"),
    ("x/0=1", "Division by zero"),
    ("", "empty"),
    ("   ", "empty"),
    ("1=1", "variable"),
    ("2+2", "relation"),
    ("x", "relation"),
    ("x==1", "relation"),
    ("1<x<3", "relation"),
    ("=x", "relation"),
    ("x=", "incomplete"),
    ("x=+1", "Unexpected"),
    ("x+*1=0", "Unexpected"),
    ("x and y=1", "relation"),
    ("x=1 and", "incomplete"),
    ("and x=1", "relation"),
    ("x=1 and and y=2", "relation"),
    ("(x=1 and y=2)", "outside parentheses"),
    (None, "empty"),
    (5, "empty"),
]


class StackEquationAllowlistTests(unittest.TestCase):
    def test_supported_problems_pass(self):
        for equation in SUPPORTED:
            with self.subTest(equation=equation):
                validate_stack_equation(equation)

    def test_rejected_with_a_reason(self):
        for equation, fragment in REJECTED:
            with self.subTest(equation=equation):
                with self.assertRaises(StackConfigurationError) as ctx:
                    validate_stack_equation(equation)
                self.assertIn(fragment, str(ctx.exception))
                self.assertNotEqual(ctx.exception.code, "invalid_config")

    def test_exactly_the_length_limit_passes(self):
        equation = "x=" + "1" * 6
        self.assertLessEqual(len(equation), stack_v1.MAX_STACK_EQUATION_CHARS)
        validate_stack_equation(equation)
        padded = "x+" + "1+" * 97 + "11=0"
        self.assertEqual(len(padded), stack_v1.MAX_STACK_EQUATION_CHARS)
        validate_stack_equation(padded)
        with self.assertRaises(StackConfigurationError):
            validate_stack_equation(padded + " ")

    def test_question_definition_only_embeds_validated_text(self):
        definition = stack_v1._question_definition("x+y=3 and x-y=1 and x>0")
        self.assertIn("ta:[x+y=3 nounand x-y=1 nounand x>0];", definition)
        definition = stack_v1._question_definition("x=1 or x=2")
        self.assertIn("ta:[x=1 nounor x=2];", definition)
        self.assertNotIn("SOL=", definition)
        solving = stack_v1._question_definition("x+y=3 and x-y=1", solve=True)
        self.assertIn("radcan(solve([x+y=3,x-y=1],[x,y]))", solving)
        self.assertIn("SOL={#mcdt_sol#}@@", solving)
        solving_ineq = stack_v1._question_definition("x^2 - 4 <= 0", solve=True)
        self.assertIn("fourier_elim([x^2 - 4 <= 0],[x])", solving_ineq)

    def test_problem_kinds_and_assume_pos(self):
        # evaluate
        for expr in (
            "1/2 + 1/3",
            "S = pi*5^2",
            "u_n = 2 + (n-1)*3",
            "u_1 = 5",
            "S_5 = 2*(3^5-1)/(3-1)",
            "gcd(24,36)",
            "lcm(12,18,24)",
            "2.5*pi",
            "sqrt(8)",
            "1/sqrt(2)",
            "binomial(10,3)",
            "C(10,3)",
            "5!",
            "20!",
        ):
            with self.subTest(kind="evaluate", expr=expr):
                validate_stack_equation(expr, kind="evaluate")

        for bad in (
            "1,2",
            "gcd(1,2),3",
            "(1,2)",
            "gcd(1)",
            "gcd(1,2,3,4,5)",
            "x+1=2",
            "C(10)",
            "C(10,3,1)",
            "21!",
            "x!",
            "(5!)!",
        ):
            with self.subTest(kind="evaluate_bad", expr=bad):
                with self.assertRaises(StackConfigurationError):
                    validate_stack_equation(bad, kind="evaluate")

        # equation exp/log
        for expr in (
            "2^x = 8",
            "3^(2*x-1) = 27",
            "e^x = 5",
            "ln(x) = 2",
            "lg(x) = 2",
            "logbase(x, 2) = 3",
        ):
            with self.subTest(kind="equation_exp_log", expr=expr):
                validate_stack_equation(expr, kind="equation")

        for bad in ("x^x = 1", "2^(2^x) = 8", "log(x) = 2", "logbase(x) = 1", "5! = x"):
            with self.subTest(kind="equation_exp_log_bad", expr=bad):
                with self.assertRaises(StackConfigurationError):
                    validate_stack_equation(bad, kind="equation")

        # algebraic kinds: derivative, integral, vector, set
        validate_stack_equation("x^2*sin(x) + sqrt(x)", kind="derivative")
        validate_stack_equation("2*x + cos(x)", kind="integral")
        validate_stack_equation("[1, 2] + [3, 4]", kind="vector")
        validate_stack_equation("[1, 2] . [3, 4]", kind="vector")
        validate_stack_equation("union({1, 2}, {2, 3})", kind="set")
        validate_stack_equation("{}", kind="set")
        for kind, bad in (
            ("derivative", "x + y"),
            ("derivative", "2*x = 4"),
            ("integral", "5"),
            ("vector", "1 + 2"),
            ("vector", "[1, 2"),
            ("set", "[1, 2]"),
            ("set", "union({1, 2})"),
        ):
            with self.subTest(kind=kind, bad=bad):
                with self.assertRaises(StackConfigurationError):
                    validate_stack_equation(bad, kind=kind)

        # expand & factor
        validate_stack_equation("(x+1)^2", kind="expand")
        validate_stack_equation("x^2-4", kind="factor")
        with self.assertRaises(StackConfigurationError):
            validate_stack_equation("x+y", kind="factor")
        with self.assertRaises(StackConfigurationError):
            validate_stack_equation("x^2=4", kind="factor")
        with self.assertRaises(StackConfigurationError):
            validate_stack_equation("(x+1)^2=0", kind="expand")

        # prime_factor
        validate_stack_equation("360", kind="prime_factor")
        for bad in ("1", "0", "360=2^3*3^2*5", "x", "2*3"):
            with self.subTest(kind="prime_factor_bad", expr=bad):
                with self.assertRaises(StackConfigurationError):
                    validate_stack_equation(bad, kind="prime_factor")

        # assume_pos
        validate_stack_equation("c^2=3^2+4^2", kind="equation", assume_pos=True)
        for kind in ("evaluate", "expand", "factor", "prime_factor"):
            with self.assertRaises(StackConfigurationError):
                validate_stack_equation("x" if kind != "prime_factor" else "12", kind=kind, assume_pos=True)

    def test_decimal_to_fraction_rewrite(self):
        self.assertEqual(stack_v1._stack_expression("0.4*x+1.2=3.6"), "(2/5)*x+(6/5)=(18/5)")
        self.assertEqual(stack_v1._stack_expression("2.5*pi", kind="evaluate"), "(5/2)*pi")
