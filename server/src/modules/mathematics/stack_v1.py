"""Synchronous STACK REST adapter for free-form equation exercises (stack_v1).

Set ``STACK_API_URL`` to the trusted STACK REST ``/grade`` endpoint.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
import os
import re
import threading
from typing import Literal

import httpx

CheckStatus = Literal["valid", "invalid", "unsupported", "check_failed"]
ProblemKind = Literal[
    "equation",
    "evaluate",
    "expand",
    "factor",
    "prime_factor",
    "derivative",
    "integral",
    "vector",
    "set",
]
PROBLEM_KINDS: tuple[ProblemKind, ...] = (
    "equation",
    "evaluate",
    "expand",
    "factor",
    "prime_factor",
    "derivative",
    "integral",
    "vector",
    "set",
)
ALGEBRAIC_KINDS: frozenset[ProblemKind] = frozenset(
    {"derivative", "integral", "vector", "set"}
)


STACK_VERSION = "stack_v1"
MAX_STACK_EQUATION_CHARS = 200
MAX_STACK_NUMBER_DIGITS = 6
MAX_STACK_EXPONENT = 10
MAX_PRIME_FACTOR_EXPONENT = 20
MAX_STACK_POWERS = 6
MAX_STACK_LINE_CHARS = 1024
MAX_STACK_STEPS = 50
# The deployed STACK grader accepts 15 equiv lines including the original problem.
MAX_STACK_EQUIV_STEPS = 14
MAX_STACK_ANSWER_CHARS = 10_240
MAX_STACK_RESPONSE_BYTES = 65_536
STACK_TIMEOUT_SECONDS = 8.0


def _read_max_concurrency() -> int:
    try:
        value = int(os.getenv("STACK_MAX_CONCURRENCY", ""))
    except ValueError:
        return 10
    return value if value > 0 else 10


# ponytail: single-worker in-process semaphore without per-user Redis rate limiting;
# add a Redis sliding-window rate limiter when scaling across multiple workers or public traffic.
STACK_MAX_CONCURRENCY = _read_max_concurrency()
_stack_slots_lock = threading.Lock()
_stack_slots: threading.Semaphore | None = None


def _get_slots() -> threading.Semaphore:
    global _stack_slots
    if _stack_slots is None:
        with _stack_slots_lock:
            if _stack_slots is None:
                _stack_slots = threading.Semaphore(STACK_MAX_CONCURRENCY)
    return _stack_slots


_LINE_SEPARATORS = ("\r", "\n", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029")


class StackConfigurationError(ValueError):
    """The teacher-authored equation is outside the supported STACK domain.

    `code` and `params` let the UI show the message in its own language.
    """

    def __init__(self, message: str, code: str = "invalid_config", **params):
        super().__init__(message)
        self.code, self.params = code, params


class StackStudentInputError(ValueError):
    """A student step exceeds the bounded single-line submission shape."""


class StackTechnicalError(RuntimeError):
    """STACK was unavailable or returned a response outside its REST contract."""


@dataclass(frozen=True)
class StackCheck:
    status: CheckStatus
    terminal: bool = False
    feedback: str | None = None


_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)?|[A-Za-z_][A-Za-z_0-9]*|<=|>=|[=<>+\-*/^(),!\[\]{}.]")
_RELATIONS = ("=", "<", ">", "<=", ">=")
_LEARNER_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
_VAR_NAME_RE = re.compile(r"^(?:[A-Za-z]|[A-Za-z]_[A-Za-z0-9]{1,3})$")
FORBIDDEN_VARIABLE_NAMES = frozenset({"e", "i"})
MAX_FACTORIAL_N = 20

_KEYWORDS_BY_KIND: dict[ProblemKind, frozenset[str]] = {
    "equation": frozenset({"sqrt", "abs", "pi", "e", "ln", "lg", "logbase", "and", "or"}),
    "evaluate": frozenset({"sqrt", "abs", "pi", "gcd", "lcm", "binomial", "C"}),
    "expand": frozenset({"abs", "pi"}),
    "factor": frozenset({"abs", "pi"}),
    "prime_factor": frozenset(),
    "derivative": frozenset({"sin", "cos", "tan", "exp", "ln", "sqrt", "abs", "pi", "e"}),
    "integral": frozenset({"sin", "cos", "tan", "exp", "ln", "sqrt", "abs", "pi", "e"}),
    "vector": frozenset({"sqrt", "abs", "pi"}),
    "set": frozenset({"union", "intersection", "setdifference"}),
}
_FUNCTIONS = frozenset({
    "sqrt", "abs", "gcd", "lcm", "binomial", "C", "ln", "lg", "logbase",
    "sin", "cos", "tan", "exp", "union", "intersection", "setdifference",
})
_TWO_ARG_FUNCTIONS = frozenset({"binomial", "C", "logbase", "union", "intersection", "setdifference"})
_CONSTANTS = frozenset({"pi", "e"})
_DECIMAL_LITERAL = re.compile(r"\b\d+\.\d+\b")


def _is_allowed_variable(token: str) -> bool:
    return bool(_VAR_NAME_RE.match(token)) and token not in FORBIDDEN_VARIABLE_NAMES


def _extract_variables(expression: str, kind: ProblemKind = "equation") -> tuple[str, ...]:
    keywords = _KEYWORDS_BY_KIND[kind]
    seen: list[str] = []
    for match in _LEARNER_IDENTIFIER.finditer(expression):
        token = match.group()
        if token == "C" and kind == "evaluate" and re.match(r"\s*\(", expression[match.end():]):
            continue
        if token not in keywords and _is_allowed_variable(token) and token not in seen:
            seen.append(token)
        elif token == "C" and kind == "evaluate" and token not in seen:
            seen.append(token)
    return tuple(seen)


def validate_stack_equation(
    equation, *, kind: ProblemKind = "equation", assume_pos: bool = False
) -> None:
    """Allowlist for the teacher's problem, the only teacher text that reaches STACK.

    Raises StackConfigurationError with a short reason for the teacher.
    """
    if kind not in PROBLEM_KINDS:
        raise StackConfigurationError("Unsupported problem kind", "unsupported_kind")
    if assume_pos and kind != "equation":
        raise StackConfigurationError(
            "Positive variable assumption is only supported for equations",
            "assume_pos_not_supported",
        )
    if not isinstance(equation, str) or not equation.strip():
        raise StackConfigurationError("The equation is empty", "empty")
    if len(equation) > MAX_STACK_EQUATION_CHARS:
        raise StackConfigurationError(
            f"The equation is longer than {MAX_STACK_EQUATION_CHARS} characters",
            "too_long",
            max=MAX_STACK_EQUATION_CHARS,
        )
    tokens, pos = [], 0
    while pos < len(equation):
        if equation[pos] == " ":
            pos += 1
            continue
        match = _TOKEN.match(equation, pos)
        if not match:
            token = repr(equation[pos])
            raise StackConfigurationError(
                f"The character {token} is not allowed", "char_not_allowed", token=token
            )
        tokens.append(match.group())
        pos = match.end()

    if kind == "prime_factor":
        if len(tokens) != 1 or not tokens[0].isdigit():
            raise StackConfigurationError(
                "Prime factorization problems must be a single integer >= 2",
                "prime_factor_integer",
            )
        if len(tokens[0]) > MAX_STACK_NUMBER_DIGITS:
            raise StackConfigurationError(
                f"Numbers may have at most {MAX_STACK_NUMBER_DIGITS} digits",
                "number_too_long",
                max=MAX_STACK_NUMBER_DIGITS,
            )
        if int(tokens[0]) < 2:
            raise StackConfigurationError(
                "Prime factorization problems must be an integer >= 2",
                "prime_factor_integer",
            )
        return

    keywords = _KEYWORDS_BY_KIND[kind]
    max_exponent = MAX_STACK_EXPONENT
    after_operand = False
    exponent_next = const_exp_next = after_exponent = False
    function = None
    # per open bracket: [tag ("sqrt"|"gcd_lcm"|"two_arg"|"exp_group"|"vector"|"set"|"group"), contains_variable, arg_count]
    frames: list[list] = []
    clause_relations = powers = 0
    saw_vector = saw_set = False
    distinct_vars: set[str] = set()
    previous = None
    star = ("Write * between factors, for example 2*x instead of 2x", "implicit_multiplication")
    for idx, token in enumerate(tokens):
        chained, after_exponent = after_exponent, False
        if const_exp_next:
            const_exp_next = False
            if token == "(":
                frames.append(["exp_group", False, 0])
                after_operand = False
            elif token.isdigit() and int(token) <= max_exponent:
                after_exponent, after_operand = True, True
            elif _is_allowed_variable(token) and token not in keywords:
                for frame in frames:
                    frame[1] = True
                distinct_vars.add(token)
                after_exponent, after_operand = True, True
            else:
                raise StackConfigurationError(
                    f"An exponent must be a whole number from 0 to {max_exponent}, a variable, or a parenthesized expression",
                    "exponent",
                    max=max_exponent,
                )
        elif exponent_next:
            if not token.isdigit() or int(token) > max_exponent:
                raise StackConfigurationError(
                    f"An exponent must be a whole number from 0 to {max_exponent}",
                    "exponent",
                    max=max_exponent,
                )
            exponent_next, after_exponent, after_operand = False, True, True
        elif function:
            if token != "(":
                raise StackConfigurationError(
                    f"{function} must be followed by (", "function_paren", name=function
                )
            if function == "sqrt":
                tag = "sqrt"
            elif function in ("gcd", "lcm"):
                tag = "gcd_lcm"
            elif function in _TWO_ARG_FUNCTIONS:
                tag = "two_arg"
            else:
                tag = "group"
            frames.append([tag, False, 1 if tag in ("gcd_lcm", "two_arg") else 0])
            function, after_operand = None, False
        elif token[0] in "0123456789":
            if after_operand:
                raise StackConfigurationError(*star)
            integer, _, fraction = token.partition(".")
            if max(len(integer), len(fraction)) > MAX_STACK_NUMBER_DIGITS:
                raise StackConfigurationError(
                    f"Numbers may have at most {MAX_STACK_NUMBER_DIGITS} digits",
                    "number_too_long",
                    max=MAX_STACK_NUMBER_DIGITS,
                )
            if previous == "/" and float(token) == 0:
                raise StackConfigurationError("Division by zero", "division_by_zero")
            after_operand = True
        elif token == "C" and kind == "evaluate" and idx + 1 < len(tokens) and tokens[idx + 1] == "(":
            if after_operand:
                raise StackConfigurationError(*star)
            function = token
        elif token in keywords and token in _FUNCTIONS and token != "C":
            if after_operand:
                raise StackConfigurationError(*star)
            function = token
        elif token in keywords and token in _CONSTANTS:
            if after_operand:
                raise StackConfigurationError(*star)
            after_operand = True
        elif token in ("and", "or") and token in keywords:
            if not after_operand or frames or clause_relations != 1:
                raise StackConfigurationError(
                    f"Use {token} only between complete relations such as x+y=3 {token} x-y=1",
                    "connective",
                    token=token,
                )
            clause_relations, after_operand = 0, False
        elif _is_allowed_variable(token) and (token not in keywords or token == "C"):
            if after_operand:
                raise StackConfigurationError(*star)
            for frame in frames:
                frame[1] = True
            distinct_vars.add(token)
            after_operand = True
        elif token == "log":
            raise StackConfigurationError(
                "Use ln(x) for natural log, lg(x) for base-10 log, or logbase(x, b)",
                "name_not_allowed",
                token="'log'",
            )
        elif token[0].isalpha() or token[0] == "_":
            name = repr(token[:20])
            raise StackConfigurationError(
                f"The name {name} is not allowed; write * for multiplication",
                "name_not_allowed",
                token=name,
            )
        elif token == ",":
            if (
                not after_operand
                or not frames
                or frames[-1][0] not in ("gcd_lcm", "two_arg", "vector", "set")
            ):
                raise StackConfigurationError(
                    "The character ',' is not allowed here",
                    "char_not_allowed",
                    token="','",
                )
            frames[-1][2] += 1
            max_args = {"two_arg": 2, "gcd_lcm": 4, "vector": 6, "set": 20}[frames[-1][0]]
            if frames[-1][2] > max_args:
                raise StackConfigurationError(
                    f"Too many arguments or elements (max {max_args})",
                    "function_args",
                )
            after_operand = False
        elif token == "[":
            if kind != "vector" or after_operand:
                raise StackConfigurationError(
                    "The character '[' is only allowed for vectors",
                    "char_not_allowed",
                    token="'['",
                )
            frames.append(["vector", False, 1])
            saw_vector = True
            after_operand = False
        elif token == "]":
            if kind != "vector":
                raise StackConfigurationError(
                    "The character ']' is not allowed",
                    "char_not_allowed",
                    token="']'",
                )
            if not after_operand or not frames or frames[-1][0] != "vector":
                raise StackConfigurationError("Brackets are not balanced", "parentheses")
            frames.pop()
            after_operand = True
        elif token == "{":
            if kind != "set" or after_operand:
                raise StackConfigurationError(
                    "The character '{' is only allowed for sets",
                    "char_not_allowed",
                    token="'{'",
                )
            frames.append(["set", False, 1])
            saw_set = True
            after_operand = False
        elif token == "}":
            if (
                kind != "set"
                or not frames
                or frames[-1][0] != "set"
                or (not after_operand and previous != "{")
            ):
                raise StackConfigurationError("Braces are not balanced", "parentheses")
            frames.pop()
            after_operand = True
        elif token == ".":
            if kind != "vector" or not after_operand:
                raise StackConfigurationError(
                    "The character '.' is not allowed",
                    "char_not_allowed",
                    token="'.'",
                )
            after_operand = False
        elif token == "!":
            if (
                kind != "evaluate"
                or not after_operand
                or previous is None
                or not previous.isdigit()
                or int(previous) > MAX_FACTORIAL_N
            ):
                raise StackConfigurationError(
                    f"Factorial '!' is only allowed on whole numbers 0..{MAX_FACTORIAL_N} in evaluate mode",
                    "char_not_allowed",
                    token="'!'",
                )
            after_operand = True
        elif token == "(":
            if after_operand:
                raise StackConfigurationError(*star)
            frames.append(["group", False, 0])
        elif token == ")":
            if not after_operand or not frames:
                raise StackConfigurationError("Parentheses are not balanced", "parentheses")
            if frames[-1][0] in ("vector", "set"):
                raise StackConfigurationError("Parentheses are not balanced", "parentheses")
            tag, has_var, arg_count = frames.pop()
            if tag == "sqrt" and has_var and kind not in ("derivative", "integral"):
                raise StackConfigurationError(
                    "Square roots of an expression with a variable are not supported",
                    "sqrt_variable",
                )
            if tag == "gcd_lcm" and not (2 <= arg_count <= 4):
                raise StackConfigurationError(
                    "gcd and lcm require 2 to 4 arguments",
                    "function_args",
                )
            if tag == "two_arg" and arg_count != 2:
                raise StackConfigurationError(
                    "This function requires exactly 2 arguments",
                    "function_args",
                )
            if tag == "exp_group":
                after_exponent = True
        elif token in _RELATIONS:
            if kind in ("expand", "factor", *ALGEBRAIC_KINDS):
                raise StackConfigurationError(
                    "Relations (=, <, >, <=, >=) are not allowed for this problem kind",
                    "relation_not_allowed",
                )
            if kind == "evaluate":
                if (
                    token != "="
                    or not after_operand
                    or frames
                    or clause_relations
                    or idx != 1
                    or not _is_allowed_variable(tokens[0])
                    or (tokens[0] in keywords and tokens[0] != "C")
                ):
                    raise StackConfigurationError(
                        "Evaluation problems may only use '=' as <var> = <expression>",
                        "relation",
                    )
            elif not after_operand or frames or clause_relations:
                raise StackConfigurationError(
                    "Each part needs exactly one relation (=, <, >, <=, >=) outside parentheses",
                    "relation",
                )
            clause_relations, after_operand = 1, False
        elif token == "-":
            after_operand = False
        elif not after_operand:
            raise StackConfigurationError(
                f"Unexpected {token!r}", "unexpected", token=repr(token)
            )
        elif token == "^":
            powers += 1
            if chained or powers > MAX_STACK_POWERS or any(f[0] == "exp_group" for f in frames):
                raise StackConfigurationError(
                    "Chained, nested, or too many powers are not supported", "powers"
                )
            if (
                kind == "equation"
                and previous is not None
                and (previous[0].isdigit() or (previous in keywords and previous in _CONSTANTS))
            ):
                const_exp_next, after_operand = True, False
            else:
                exponent_next, after_operand = True, False
        else:
            after_operand = False
        previous = token
    if function or exponent_next or const_exp_next or frames:
        raise StackConfigurationError(
            "Parentheses are not balanced or the equation is incomplete", "incomplete"
        )
    if not after_operand:
        raise StackConfigurationError(
            "The expression is incomplete", "incomplete"
        )
    if kind == "equation":
        if clause_relations != 1:
            raise StackConfigurationError(
                "Each part needs exactly one relation and complete sides", "relation"
            )
        if not distinct_vars:
            raise StackConfigurationError(
                "The equation must contain at least one variable", "no_variable"
            )
    elif kind == "expand":
        if not distinct_vars:
            raise StackConfigurationError(
                "The expression must contain at least one variable", "no_variable"
            )
    elif kind == "factor":
        if len(distinct_vars) != 1:
            raise StackConfigurationError(
                "Factoring problems must contain exactly one variable",
                "factor_single_variable",
            )
    elif kind in ("derivative", "integral"):
        if len(distinct_vars) != 1:
            raise StackConfigurationError(
                "Derivative and integral problems must contain exactly one variable",
                "calculus_single_variable",
            )
    elif kind == "vector":
        if not saw_vector:
            raise StackConfigurationError(
                "Vector problems must contain at least one vector [a, b]",
                "vector_required",
            )
    elif kind == "set":
        if not saw_set:
            raise StackConfigurationError(
                "Set problems must contain at least one set {a, b}",
                "set_required",
            )


def _validate_line(
    line,
    *,
    problem: bool = False,
    kind: ProblemKind = "equation",
    allowed_vars: frozenset[str] = frozenset(),
) -> str:
    if (
        not isinstance(line, str)
        or not line.strip()
        or len(line) > MAX_STACK_LINE_CHARS
        or any(separator in line for separator in _LINE_SEPARATORS)
        or any(ord(character) < 32 or ord(character) == 127 for character in line)
    ):
        error = StackConfigurationError if problem else StackStudentInputError
        raise error("Each STACK answer must be one non-empty bounded line")
    if not problem:
        if "%" in line:
            raise StackStudentInputError("STACK answers may not contain %")
        if kind == "prime_factor":
            if _LEARNER_IDENTIFIER.search(line) or any(
                ch in line for ch in ("=", "<", ">", "+", "-", "/", ".", ",")
            ):
                raise StackStudentInputError(
                    "Prime factorization steps may only use integers, *, ^, and parentheses"
                )
        else:
            allowed_ids = allowed_vars | _KEYWORDS_BY_KIND[kind]
            if kind == "integral":
                allowed_ids = allowed_ids | frozenset({"c", "C"})
            if not allowed_ids.issuperset(_LEARNER_IDENTIFIER.findall(line)):
                raise StackStudentInputError(
                    "STACK answers may only use variables from the problem and supported functions"
                )
            if "," in line and kind not in ("evaluate", "vector", "set"):
                raise StackStudentInputError("Commas are not allowed for this problem kind")
    return line


_EXPONENT = re.compile(r"\s*(?:(\d+)|\(\s*(\d+)\s*\))(?![\d.])")
MAX_LEARNER_POWER = 10
MAX_LEARNER_PRIME_POWER = 20
MAX_LEARNER_POWER_DEPTH = 2
MAX_LEARNER_DIGITS = 20


def _check_learner_cost(line: str, problem: str, *, kind: ProblemKind = "equation") -> None:
    """Reject input Maxima can make arbitrarily expensive (huge powers, factorials, bignums)."""
    if line.replace(" ", "") == problem.replace(" ", ""):
        return
    max_power = MAX_LEARNER_PRIME_POWER if kind == "prime_factor" else MAX_LEARNER_POWER
    error = StackStudentInputError("STACK answer is too expensive to check")
    if "**" in line or re.search(r"\d{%d}" % (MAX_LEARNER_DIGITS + 1), line):
        raise error
    if "!" in line:
        if kind != "evaluate":
            raise error
        for match in re.finditer(r"!", line):
            before = line[:match.start()]
            num_match = re.search(r"(?<![A-Za-z_0-9.])(\d+)$", before)
            if not num_match or int(num_match.group(1)) > MAX_FACTORIAL_N:
                raise error
    groups, after_group, i = [(0, 0)], (0, 0), 0
    while i < len(line):
        char = line[i]
        if char == "(":
            groups.append((0, 0))
        elif char == ")":
            after_group = groups.pop() if len(groups) > 1 else (0, 0)
            groups[-1] = tuple(map(max, groups[-1], after_group))
            i += 1
            continue
        elif char == "^":
            match = _EXPONENT.match(line, i + 1)
            if match and int(match[1] or match[2]) <= max_power and not re.match(r"\s*\^", line[match.end():]):
                depth = after_group[0] + 1
                effective = max(int(match[1] or match[2]), 1) * max(after_group[1], 1)
                if depth > MAX_LEARNER_POWER_DEPTH or effective > max_power:
                    raise error
                groups[-1] = tuple(map(max, groups[-1], (depth, effective)))
                i = match.end()
                after_group = (0, 0)
                continue
            if kind == "equation" and after_group == (0, 0):
                prev_nonspace = line[:i].rstrip()
                if prev_nonspace and (prev_nonspace[-1].isdigit() or re.search(r"\be$", prev_nonspace)):
                    var_match = re.match(r"\s*([A-Za-z](?:_[A-Za-z0-9]{1,3})?)(?![A-Za-z_0-9])", line[i + 1:])
                    if var_match and var_match.group(1) not in FORBIDDEN_VARIABLE_NAMES:
                        i += 1 + var_match.end()
                        after_group = (0, 0)
                        continue
                    paren_match = re.match(r"\s*\(", line[i + 1:])
                    if paren_match:
                        depth_p, j = 1, i + 1 + paren_match.end()
                        while j < len(line) and depth_p > 0:
                            if line[j] in ("^", "!"):
                                raise error
                            if line[j] == "(":
                                depth_p += 1
                            elif line[j] == ")":
                                depth_p -= 1
                            j += 1
                        if depth_p == 0:
                            i = j
                            after_group = (0, 0)
                            continue
            raise error
        if char != " ":
            after_group = (0, 0)
        i += 1


_SOLVED_FORM = (
    "mcdt_vs:listofvars(first(ta)); mcdt_lo:[op(mcdt_p nounor mcdt_q),op(mcdt_p nounand mcdt_q)]; "
    "mcdt_rc(mcdt_e):=is(listofvars(mcdt_e)=[]) and freeof(%i,mcdt_e) and freeof(inf,mcdt_e) and "
    "freeof(minf,mcdt_e) and freeof(infinity,mcdt_e) and freeof(und,mcdt_e) and freeof(ind,mcdt_e) "
    "and is(ev(imagpart(rectform(mcdt_e)),simp)=0); "
    'mcdt_leaf(mcdt_e):=not atom(mcdt_e) and member(op(mcdt_e),["=","<",">","<=",">="]) and '
    '((op(mcdt_e)="=" and mcdt_rc(lhs(mcdt_e)) and mcdt_rc(rhs(mcdt_e))) or '
    '(member(lhs(mcdt_e),mcdt_vs) and mcdt_rc(rhs(mcdt_e))) or '
    '(op(mcdt_e)#"=" and member(rhs(mcdt_e),mcdt_vs) and mcdt_rc(lhs(mcdt_e)))); '
    'mcdt_sa:last(ans1); mcdt_L:flatten([subst("[",mcdt_lo[2],subst("[",mcdt_lo[1],mcdt_sa))]); '
    "mcdt_ok:every(mcdt_leaf,mcdt_L);"
)

_PRIME_FACTOR_FORM = (
    "mcdt_sa:last(ans1); "
    "mcdt_pf(mcdt_e):=if integerp(mcdt_e) then primep(mcdt_e) "
    'elseif not atom(mcdt_e) and op(mcdt_e)="^" then '
    "integerp(first(mcdt_e)) and primep(first(mcdt_e)) and integerp(second(mcdt_e)) and is(second(mcdt_e)>=2) "
    "else false; "
    'mcdt_ok:if not atom(mcdt_sa) and op(mcdt_sa)="*" then every(mcdt_pf,args(mcdt_sa)) else mcdt_pf(mcdt_sa);'
)

_RADICAL_EVAL_FORM = (
    "mcdt_sa:last(ans1); "
    'mcdt_rhs:if not atom(mcdt_sa) and op(mcdt_sa)="=" then rhs(mcdt_sa) else mcdt_sa; '
    "mcdt_sqfree(mcdt_n):=integerp(mcdt_n) and is(mcdt_n>=2) and "
    "every(lambda([mcdt_p], is(second(mcdt_p)=1)), ev(ifactors(mcdt_n),simp)); "
    "mcdt_ok_rad(mcdt_e):=if atom(mcdt_e) then true "
    "elseif is(op(mcdt_e)=sqrt) then mcdt_sqfree(first(mcdt_e)) "
    'elseif op(mcdt_e)="/" then freeof(sqrt, second(mcdt_e)) and mcdt_ok_rad(first(mcdt_e)) and mcdt_ok_rad(second(mcdt_e)) '
    "and (if integerp(first(mcdt_e)) and integerp(second(mcdt_e)) then is(ev(gcd(first(mcdt_e),second(mcdt_e)),simp)=1) else true) "
    'elseif op(mcdt_e)="*" then every(mcdt_ok_rad, args(mcdt_e)) '
    "and is(length(sublist(args(mcdt_e), lambda([mcdt_f], not freeof(sqrt, mcdt_f)))) <= 1) "
    'elseif op(mcdt_e)="+" then every(mcdt_ok_rad, args(mcdt_e)) '
    'and is(length(args(mcdt_e)) <= (if not atom(ev(ratsimp(mcdt_e),simp)) and op(ev(ratsimp(mcdt_e),simp))="+" '
    "then length(args(ev(ratsimp(mcdt_e),simp))) else 1)) "
    "else every(mcdt_ok_rad, args(mcdt_e)); "
    "mcdt_ok:mcdt_ok_rad(mcdt_rhs);"
)


def _rewrite_decimals(expr: str) -> str:
    # STACK's equiv input rejects floating-point literals (forbidfloat default);
    # rewrite finite decimals to exact fractions before sending to STACK.
    return _DECIMAL_LITERAL.sub(lambda m: f"({Fraction(m.group())})", expr)


def _normalize_student_line(expr: str, *, kind: ProblemKind = "equation") -> str:
    # MathLive ascii-math emits spaces before '(' (e.g. "gcd (24,12)") and omits '*'
    # in implicit multiplication (e.g. "3d=9", which Maxima parses as a 3d0 float).
    normalized = re.sub(
        r"\b(gcd|lcm|sqrt|abs|binomial|C|ln|lg|logbase|sin|cos|tan|exp|union|intersection|setdifference)\s+\(",
        r"\1(",
        expr,
    )
    normalized = re.sub(r"(?<![A-Za-z_])(\d+(?:\.\d+)?)(?=[A-Za-z])", r"\1*", normalized)
    if kind == "evaluate":
        normalized = re.sub(r"\bC\s*\(", "binomial(", normalized)
    return _rewrite_decimals(normalized)


def _stack_expression(problem: str, *, kind: ProblemKind = "equation") -> str:
    expr = _rewrite_decimals(problem)
    if kind == "evaluate":
        expr = re.sub(r"\bC\s*\(", "binomial(", expr)
    elif kind == "equation":
        expr = re.sub(r"\bor\b", "nounor", re.sub(r"\band\b", "nounand", expr))
    return expr


def _rewrite_log_for_solve(expr: str) -> str:
    out, i = [], 0
    while i < len(expr):
        m = re.match(r"\b(lg|logbase)\s*\(", expr[i:])
        if not m:
            out.append(expr[i])
            i += 1
            continue
        fn = m.group(1)
        j = i + m.end()
        depth, arg_start = 1, j
        args = []
        while j < len(expr) and depth > 0:
            if expr[j] == "(":
                depth += 1
            elif expr[j] == ")":
                depth -= 1
                if depth == 0:
                    args.append(expr[arg_start:j].strip())
                    break
            elif expr[j] == "," and depth == 1:
                args.append(expr[arg_start:j].strip())
                arg_start = j + 1
            j += 1
        if fn == "lg" and len(args) == 1:
            out.append(f"(log({_rewrite_log_for_solve(args[0])})/log(10))")
        elif fn == "logbase" and len(args) == 2:
            out.append(
                f"(log({_rewrite_log_for_solve(args[0])})/log({_rewrite_log_for_solve(args[1])}))"
            )
        else:
            out.append(expr[i : j + 1])
        i = j + 1
    return "".join(out)


def _solve_statements(problem: str, *, kind: ProblemKind = "equation") -> str:
    if kind in ("evaluate", "expand"):
        return " mcdt_sol:ev(expand(first(ta)),simp);"
    if kind == "factor":
        return " mcdt_sol:ev(factor(first(ta)),simp);"
    if kind == "prime_factor":
        return " mcdt_sol:ev(ifactors(first(ta)),simp);"
    equations = "[" + ",".join(
        _stack_expression(part.strip(), kind="equation")
        for part in re.split(r"\band\b", problem)
    ) + "]"
    solve_equations = "[" + ",".join(
        _rewrite_log_for_solve(_stack_expression(part.strip(), kind="equation"))
        for part in re.split(r"\band\b", problem)
    ) + "]"
    unknowns = "[" + ",".join(_extract_variables(problem, kind)) + "]"
    if "<" in problem or ">" in problem:
        return (
            f" mcdt_sol1:ev(fourier_elim({equations},{unknowns}),simp);"
            f" mcdt_sol:if is(mcdt_sol1=ev({equations},simp)) then ev(radcan(solve({solve_equations},{unknowns})),simp) else mcdt_sol1;"
        )
    return f" mcdt_sol:ev(radcan(solve({solve_equations},{unknowns})),simp);"


def _algebraic_question_definition(
    problem: str,
    *,
    kind: ProblemKind,
    solve: bool = False,
) -> str:
    expr = _stack_expression(problem, kind=kind)
    if kind == "derivative":
        qvars = f"mcdt_v:first(listofvars({expr})); ta:ev(diff({expr},mcdt_v),simp);"
        node0_test, node0_opt = "Diff", "\n        testoptions: mcdt_v"
    elif kind == "integral":
        qvars = f"mcdt_v:first(listofvars({expr})); ta:ev(integrate({expr},mcdt_v),simp)+c;"
        node0_test, node0_opt = "Int", "\n        testoptions: mcdt_v"
    elif kind == "vector":
        qvars = f"ta:ev({expr},simp);"
        node0_test, node0_opt = "EqualComAss", ""
    else:  # set
        qvars = f"ta:ev({expr},simp);"
        node0_test, node0_opt = "Sets", ""
    sol_var = " mcdt_sol:ta;" if solve else ""
    sol_fb = (
        "        truefeedback: 'SOL={#mcdt_sol#}@@'\n        falsefeedback: 'SOL={#mcdt_sol#}@@'\n"
        if solve
        else ""
    )
    return f"""name: MathCDT STACK checker
questiontext: '[[input:ans1]] [[validation:ans1]]'
questionvariables: '{qvars}{sol_var}'
questionsimplify: '0'
assumereal: '1'
specificfeedback: '[[feedback:prt1]]'
input:
  - name: ans1
    type: algebraic
    tans: ta
    insertstars: '1'
    mustverify: '0'
    showvalidation: '1'
prt:
  - name: prt1
    autosimplify: '0'
    node:
      - name: '0'
        answertest: {node0_test}{node0_opt}
        sans: ans1
        tans: ta
        quiet: '{"0" if solve else "1"}'
        truescore: '0'
        truenextnode: '1'
        falsescore: '0'
        trueanswernote: chain-valid
        falseanswernote: chain-invalid
{sol_fb}      - name: '1'
        answertest: AlgEquiv
        sans: 'true'
        tans: 'true'
        quiet: '1'
        truescore: '1'
        falsescore: '0'
        trueanswernote: final-answer
        falseanswernote: continue-working
"""


def _question_definition(
    problem: str,
    *,
    kind: ProblemKind = "equation",
    assume_pos: bool = False,
    solve: bool = False,
) -> str:
    if kind in ALGEBRAIC_KINDS:
        return _algebraic_question_definition(problem, kind=kind, solve=solve)
    solving = ""
    if solve:
        solving = "        truefeedback: 'SOL={#mcdt_sol#}@@'\n        falsefeedback: 'SOL={#mcdt_sol#}@@'\n"
    assumption = "assume_pos" if (kind == "equation" and assume_pos) else "assume_real"
    if kind == "equation":
        fv = _SOLVED_FORM
        node1_test, node1_opt, node1_sans, node1_tans = "AlgEquiv", "", "mcdt_ok", "'true'"
    elif kind == "evaluate":
        if re.search(r"\bsqrt\s*\(", problem):
            fv = _RADICAL_EVAL_FORM
            node1_test, node1_opt, node1_sans, node1_tans = "AlgEquiv", "", "mcdt_ok", "'true'"
        else:
            fv = "mcdt_sa:last(ans1); mcdt_tgt:ev(expand(first(ta)),simp);"
            node1_test, node1_opt, node1_sans, node1_tans = "EqualComAss", "", "mcdt_sa", "mcdt_tgt"
    elif kind == "expand":
        fv = "mcdt_sa:last(ans1); mcdt_tgt:ev(expand(first(ta)),simp);"
        node1_test, node1_opt, node1_sans, node1_tans = "Expanded", "", "mcdt_sa", "mcdt_tgt"
    elif kind == "factor":
        fv = "mcdt_sa:last(ans1); mcdt_tgt:ev(factor(first(ta)),simp); mcdt_v:first(listofvars(first(ta)));"
        node1_test, node1_opt, node1_sans, node1_tans = "FacForm", "mcdt_v", "mcdt_sa", "mcdt_tgt"
    else:  # prime_factor
        fv = _PRIME_FACTOR_FORM
        node1_test, node1_opt, node1_sans, node1_tans = "AlgEquiv", "", "mcdt_ok", "'true'"
    node1_opt_line = f"\n        testoptions: {node1_opt}" if node1_opt else ""
    return f"""name: MathCDT STACK checker
questiontext: '[[input:ans1]] [[validation:ans1]]'
questionvariables: 'ta:[{_stack_expression(problem, kind=kind)}];{_solve_statements(problem, kind=kind) if solve else ""}'
questionsimplify: '0'
assumereal: '1'
specificfeedback: '[[feedback:prt1]]'
input:
  - name: ans1
    type: equiv
    tans: ta
    insertstars: '1'
    mustverify: '0'
    showvalidation: '1'
    options: 'firstline,{assumption}'
prt:
  - name: prt1
    autosimplify: '0'
    feedbackvariables: '{fv}'
    node:
      - name: '0'
        answertest: EquivFirst
        testoptions: {assumption}
        sans: ans1
        tans: ta
        quiet: '0'
        truescore: '0'
        truenextnode: '1'
        falsescore: '0'
        trueanswernote: chain-valid
        falseanswernote: chain-invalid
      - name: '1'
        answertest: {node1_test}{node1_opt_line}
        sans: {node1_sans}
        tans: {node1_tans}
        quiet: '{"0" if solve else "1"}'
        truescore: '1'
        falsescore: '0'
        trueanswernote: final-answer
        falseanswernote: continue-working
{solving}"""


def _parse_grade_response(payload) -> StackCheck:
    if not isinstance(payload, dict) or type(payload.get("isgradable")) is not bool:
        raise StackTechnicalError("Malformed STACK response")
    if not payload["isgradable"]:
        if payload.get("prtresults") not in ([], {}):
            raise StackTechnicalError("Malformed STACK response")
        return StackCheck("unsupported")

    results = payload.get("prtresults")
    prt = results.get("prt1") if isinstance(results, dict) else None
    if not isinstance(prt, dict) or prt.get("errors") or prt.get("fverrors"):
        raise StackTechnicalError("Malformed STACK response")
    notes = prt.get("prtanswernotes")
    if not isinstance(notes, list):
        raise StackTechnicalError("Malformed STACK response")
    flat_notes = []
    pending = list(notes)
    while pending:
        note = pending.pop()
        if isinstance(note, str):
            flat_notes.append(note)
        elif isinstance(note, list):
            pending.extend(note)
        else:
            raise StackTechnicalError("Malformed STACK response")

    chain_notes = {note for note in flat_notes if note in ("chain-valid", "chain-invalid")}
    final_notes = {note for note in flat_notes if note in ("final-answer", "continue-working")}
    if len(chain_notes) != 1:
        raise StackTechnicalError("Malformed STACK response")
    if "chain-invalid" in chain_notes:
        if final_notes:
            raise StackTechnicalError("Malformed STACK response")
        return StackCheck("invalid")
    if len(final_notes) != 1:
        raise StackTechnicalError("Malformed STACK response")
    return StackCheck("valid", terminal="final-answer" in final_notes)


def _post_stack(
    problem: str,
    lines: tuple[str, ...],
    *,
    kind: ProblemKind = "equation",
    assume_pos: bool = False,
    wait_for_slot: bool,
    solve: bool = False,
) -> dict:
    validate_stack_equation(problem, kind=kind, assume_pos=assume_pos)
    url = (os.getenv("STACK_API_URL") or "").strip()
    if not url:
        raise StackTechnicalError("STACK endpoint is not configured")
    if kind in ALGEBRAIC_KINDS:
        answer_text = "0" if solve else _normalize_student_line(lines[-1], kind=kind)
    else:
        answer_text = "\n".join(_normalize_student_line(line, kind=kind) for line in (problem, *lines))
    request_body = {
        "questionDefinition": _question_definition(
            problem, kind=kind, assume_pos=assume_pos, solve=solve
        ),
        "answers": {"ans1": answer_text},
    }
    slots = _get_slots()
    if wait_for_slot:
        if not slots.acquire(timeout=STACK_TIMEOUT_SECONDS):
            raise StackTechnicalError("STACK is busy")
    elif not slots.acquire(blocking=False):
        raise StackTechnicalError("STACK is busy")
    try:
        with httpx.Client(timeout=STACK_TIMEOUT_SECONDS) as client:
            response = client.post(url, json=request_body)
        if response.status_code != 200 or len(response.content) > MAX_STACK_RESPONSE_BYTES:
            raise StackTechnicalError("STACK returned an unexpected response")
        return response.json()
    except StackTechnicalError:
        raise
    except Exception:
        raise StackTechnicalError("STACK request failed") from None
    finally:
        slots.release()


@dataclass(frozen=True)
class StackSolve:
    status: Literal["ok", "no_real_solution", "unsolved", "invalid"]
    reason: str | None = None
    solution: str | None = None

    @property
    def message(self) -> str | None:
        return SOLVE_MESSAGES.get(self.reason) if self.reason else None


SOLVE_MESSAGES = {
    "unreadable": "The checker cannot read this equation",
    "already_solved": "The equation is already in solved form",
    "unsolved": "The checker could not solve this equation automatically",
    "identity": "The equation is true for every value (an identity)",
    "no_real_solution": "The equation has no real solution",
}


def _solved_piece(piece: str, variables: tuple[str, ...]) -> bool:
    if not variables:
        return False
    var_alt = "|".join(re.escape(v) for v in variables)
    return len(re.findall(rf"\b(?:{var_alt})\b", piece)) == 1 and bool(
        re.match(rf"\s*(?:{var_alt})\s*(?:<=|>=|=|<|>)", piece)
        or re.search(rf"(?:<=|>=|=|<|>)\s*(?:{var_alt})\s*$", piece)
    )


def _format_ifactors(solution: str) -> str | None:
    pairs = re.findall(r"\[(\d+)\s*,\s*(\d+)\]", solution)
    if not pairs:
        return None
    parts = [p if e == "1" else f"{p}^{e}" for p, e in pairs]
    return " * ".join(parts)


def _is_prime_int(n: int) -> bool:
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    d = 3
    while d * d <= n:
        if n % d == 0:
            return False
        d += 2
    return True


_TRIVIAL_VAR = r"(?:[A-Za-z](?:_[A-Za-z0-9]{1,3})?)"
_TRIVIAL_CONST = r"(?:[+-]?\d+(?:/\d+)?)"
_TRIVIAL_OP = r"(?:<=|>=|=|<|>)"
_TRIVIAL_EQ_LEFT = re.compile(rf"^{_TRIVIAL_VAR}\s*{_TRIVIAL_OP}\s*{_TRIVIAL_CONST}$")
_TRIVIAL_EQ_RIGHT = re.compile(rf"^{_TRIVIAL_CONST}\s*{_TRIVIAL_OP}\s*{_TRIVIAL_VAR}$")


def is_trivially_already_solved(problem: str, *, kind: ProblemKind = "equation") -> bool:
    """Fast local check for expressions already in terminal/solved form."""
    text = problem.strip()
    if not text:
        return False
    if kind == "equation":
        pieces = [p.strip() for p in re.split(r"\b(?:and|or)\b", text) if p.strip()]
        if not pieces:
            return False
        for piece in pieces:
            if not (_TRIVIAL_EQ_LEFT.match(piece) or _TRIVIAL_EQ_RIGHT.match(piece)):
                return False
        return True
    if kind == "evaluate":
        return bool(re.fullmatch(_TRIVIAL_CONST, text.replace(" ", "")))
    if kind == "prime_factor":
        compact = text.replace(" ", "")
        if re.fullmatch(r"\d+", compact):
            return _is_prime_int(int(compact))
        factors = compact.split("*")
        for factor in factors:
            m = re.fullmatch(r"(\d+)(?:\^(\d+))?", factor)
            if not m or not _is_prime_int(int(m.group(1))):
                return False
            if m.group(2) is not None and int(m.group(2)) < 2:
                return False
        return True
    return False


def solve_stack_equation(
    problem: str, *, kind: ProblemKind = "equation", assume_pos: bool = False
) -> StackSolve:
    """Ask STACK/Maxima to solve a teacher problem so the teacher can preview it."""
    validate_stack_equation(problem, kind=kind, assume_pos=assume_pos)
    solve = kind != "equation" or not re.search(r"\bor\b", problem)
    payload = _post_stack(
        problem, (), kind=kind, assume_pos=assume_pos, wait_for_slot=True, solve=solve
    )
    found = re.search(r"SOL=(.*?)@@", str((payload.get("prts") or {}).get("prt1", "")), re.DOTALL)
    solution = found.group(1).strip() if found else None
    if kind in ALGEBRAIC_KINDS:
        return StackSolve("ok", None, solution) if solution else StackSolve("unsolved", "unsolved")
    check = _parse_grade_response(payload)
    if check.status != "valid":
        return StackSolve("invalid", "unreadable")
    if check.terminal and not (
        kind == "evaluate" and re.search(r"\b(?:gcd|lcm|binomial|C)\s*\(|!", problem)
    ):
        return StackSolve("invalid", "already_solved")
    unsolved = StackSolve("unsolved", "unsolved")
    if not solution:
        return unsolved
    if kind == "prime_factor":
        formatted = _format_ifactors(solution)
        return StackSolve("ok", None, formatted) if formatted else unsolved
    if kind in ("evaluate", "expand", "factor"):
        return StackSolve("ok", None, solution)
    if solution == "universalset":
        return StackSolve("invalid", "identity")
    if solution in ("emptyset", "[]"):
        return StackSolve("no_real_solution", "no_real_solution", solution)
    pieces = [p for p in re.split(r",|\bor\b|\band\b|[\[\]{}]", solution) if p.strip()]
    variables = _extract_variables(problem, kind)
    if not all(_solved_piece(piece, variables) for piece in pieces):
        return unsolved
    if all("%i" in piece for piece in pieces):
        return StackSolve("no_real_solution", "no_real_solution", solution)
    return StackSolve("ok", None, solution)


def check_stack_step(
    problem: str,
    prior_steps: Sequence[str],
    current: str,
    *,
    kind: ProblemKind = "equation",
    assume_pos: bool = False,
) -> StackCheck:
    """Grade the current submission using the problem kind's STACK input."""
    try:
        problem = _validate_line(problem, problem=True, kind=kind)
        if not isinstance(prior_steps, Sequence) or isinstance(prior_steps, (str, bytes)):
            raise StackStudentInputError("Prior steps must be a sequence")
        step_count = len(prior_steps) + 1
        if kind not in ALGEBRAIC_KINDS and step_count > MAX_STACK_EQUIV_STEPS:
            return StackCheck(
                "unsupported",
                feedback=f"Có thể chấm tối đa {MAX_STACK_EQUIV_STEPS} bước cho dạng bài này. "
                "Hãy rút gọn lời giải rồi thử lại.",
            )
        if step_count > MAX_STACK_STEPS:
            raise StackStudentInputError("Too many submitted steps")
        allowed_vars = frozenset(_extract_variables(problem, kind))
        lines = tuple(
            _validate_line(step, kind=kind, allowed_vars=allowed_vars)
            for step in (*prior_steps, current)
        )
        for line in lines:
            _check_learner_cost(line, problem, kind=kind)
        if len(problem) + sum(len(line) for line in lines) + len(lines) > MAX_STACK_ANSWER_CHARS:
            raise StackStudentInputError("STACK answer is too large")
    except StackStudentInputError:
        return StackCheck("unsupported")
    check = _parse_grade_response(
        _post_stack(problem, lines, kind=kind, assume_pos=assume_pos, wait_for_slot=False)
    )
    if (
        check.status == "valid"
        and check.terminal
        and kind == "evaluate"
        and re.search(r"\b(?:gcd|lcm|binomial|C)\s*\(|!", lines[-1])
    ):
        return StackCheck("valid", terminal=False)
    return check


def stack_feedback(status: CheckStatus) -> str:
    messages = {
        "valid": "Bước biến đổi hợp lệ.",
        "invalid": "Bước biến đổi chưa đúng.",
        "unsupported": "Chưa thể kiểm tra đầu vào này.",
        "check_failed": "Hiện chưa thể kiểm tra do lỗi kỹ thuật. Vui lòng thử lại.",
    }
    return messages[status]
