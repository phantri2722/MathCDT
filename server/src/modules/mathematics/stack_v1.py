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
ProblemKind = Literal["equation", "evaluate", "expand", "factor", "prime_factor"]
PROBLEM_KINDS: tuple[ProblemKind, ...] = (
    "equation",
    "evaluate",
    "expand",
    "factor",
    "prime_factor",
)


STACK_VERSION = "stack_v1"
MAX_STACK_EQUATION_CHARS = 200
MAX_STACK_NUMBER_DIGITS = 6
MAX_STACK_EXPONENT = 10
MAX_PRIME_FACTOR_EXPONENT = 20
MAX_STACK_POWERS = 6
MAX_STACK_LINE_CHARS = 1024
MAX_STACK_STEPS = 50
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


_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)?|[A-Za-z_][A-Za-z_0-9]*|<=|>=|[=<>+\-*/^(),]")
_RELATIONS = ("=", "<", ">", "<=", ">=")
_LEARNER_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
_VAR_NAME_RE = re.compile(r"^(?:[A-Za-z]|[A-Za-z]_[A-Za-z0-9]{1,3})$")
FORBIDDEN_VARIABLE_NAMES = frozenset({"e", "i"})

_KEYWORDS_BY_KIND: dict[ProblemKind, frozenset[str]] = {
    "equation": frozenset({"sqrt", "abs", "pi", "and", "or"}),
    # Note: `sqrt` is excluded from `evaluate` in Phase 1 because Maxima converts
    # radicals like sqrt(8) to 2^(3/2) and leaves 1/sqrt(2) unrationalized.
    "evaluate": frozenset({"abs", "pi", "gcd", "lcm"}),
    "expand": frozenset({"abs", "pi"}),
    "factor": frozenset({"abs", "pi"}),
    "prime_factor": frozenset(),
}
_FUNCTIONS = frozenset({"sqrt", "abs", "gcd", "lcm"})
_CONSTANTS = frozenset({"pi"})
_DECIMAL_LITERAL = re.compile(r"\b\d+\.\d+\b")


def _is_allowed_variable(token: str) -> bool:
    return bool(_VAR_NAME_RE.match(token)) and token not in FORBIDDEN_VARIABLE_NAMES


def _extract_variables(expression: str, kind: ProblemKind = "equation") -> tuple[str, ...]:
    keywords = _KEYWORDS_BY_KIND[kind]
    seen: list[str] = []
    for token in _LEARNER_IDENTIFIER.findall(expression):
        if token not in keywords and _is_allowed_variable(token) and token not in seen:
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
    exponent_next = after_exponent = False
    function = None
    # per open parenthesis: [tag ("sqrt"|"gcd_lcm"|"group"), contains_variable, arg_count]
    frames: list[list] = []
    clause_relations = powers = 0
    distinct_vars: set[str] = set()
    previous = None
    star = ("Write * between factors, for example 2*x instead of 2x", "implicit_multiplication")
    for idx, token in enumerate(tokens):
        chained, after_exponent = after_exponent, False
        if exponent_next:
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
            tag = (
                "sqrt"
                if function == "sqrt"
                else ("gcd_lcm" if function in ("gcd", "lcm") else "group")
            )
            frames.append([tag, False, 1 if tag == "gcd_lcm" else 0])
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
        elif token in keywords and token in _FUNCTIONS:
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
        elif _is_allowed_variable(token) and token not in keywords:
            if after_operand:
                raise StackConfigurationError(*star)
            for frame in frames:
                frame[1] = True
            distinct_vars.add(token)
            after_operand = True
        elif token[0].isalpha() or token[0] == "_":
            name = repr(token[:20])
            raise StackConfigurationError(
                f"The name {name} is not allowed; write * for multiplication",
                "name_not_allowed",
                token=name,
            )
        elif token == ",":
            if not after_operand or not frames or frames[-1][0] != "gcd_lcm":
                raise StackConfigurationError(
                    "The character ',' is not allowed outside gcd/lcm",
                    "char_not_allowed",
                    token="','",
                )
            frames[-1][2] += 1
            if frames[-1][2] > 4:
                raise StackConfigurationError(
                    "gcd and lcm accept at most 4 arguments",
                    "function_args",
                )
            after_operand = False
        elif token == "(":
            if after_operand:
                raise StackConfigurationError(*star)
            frames.append(["group", False, 0])
        elif token == ")":
            if not after_operand or not frames:
                raise StackConfigurationError("Parentheses are not balanced", "parentheses")
            tag, has_var, arg_count = frames.pop()
            if tag == "sqrt" and has_var:
                raise StackConfigurationError(
                    "Square roots of an expression with a variable are not supported",
                    "sqrt_variable",
                )
            if tag == "gcd_lcm" and not (2 <= arg_count <= 4):
                raise StackConfigurationError(
                    "gcd and lcm require 2 to 4 arguments",
                    "function_args",
                )
        elif token in _RELATIONS:
            if kind in ("expand", "factor"):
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
                    or tokens[0] in keywords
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
            if chained or powers > MAX_STACK_POWERS:
                raise StackConfigurationError(
                    "Chained or too many powers are not supported", "powers"
                )
            exponent_next, after_operand = True, False
        else:
            after_operand = False
        previous = token
    if function or exponent_next or frames:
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
            if not allowed_ids.issuperset(_LEARNER_IDENTIFIER.findall(line)):
                raise StackStudentInputError(
                    "STACK answers may only use variables from the problem and supported functions"
                )
            if "," in line and kind != "evaluate":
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
    if "!" in line or "**" in line or re.search(r"\d{%d}" % (MAX_LEARNER_DIGITS + 1), line):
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
            if not match or int(match[1] or match[2]) > max_power or re.match(r"\s*\^", line[match.end():]):
                raise error
            depth = after_group[0] + 1
            effective = max(int(match[1] or match[2]), 1) * max(after_group[1], 1)
            if depth > MAX_LEARNER_POWER_DEPTH or effective > max_power:
                raise error
            groups[-1] = tuple(map(max, groups[-1], (depth, effective)))
            i = match.end()
            after_group = (0, 0)
            continue
        if char != " ":
            after_group = (0, 0)
        i += 1


_SOLVED_FORM = (
    "mcdt_vs:listofvars(first(ta)); mcdt_lo:[op(mcdt_p nounor mcdt_q),op(mcdt_p nounand mcdt_q)]; "
    "mcdt_rc(mcdt_e):=is(listofvars(mcdt_e)=[]) and freeof(%i,mcdt_e) and freeof(inf,mcdt_e) and "
    "freeof(minf,mcdt_e) and freeof(infinity,mcdt_e) and freeof(und,mcdt_e) and freeof(ind,mcdt_e) "
    "and is(ev(imagpart(rectform(mcdt_e)),simp)=0); "
    'mcdt_leaf(mcdt_e):=not atom(mcdt_e) and member(op(mcdt_e),["=","<",">","<=",">="]) and '
    '((member(lhs(mcdt_e),mcdt_vs) and mcdt_rc(rhs(mcdt_e))) or '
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


def _rewrite_decimals(expr: str) -> str:
    # STACK's equiv input rejects floating-point literals (forbidfloat default);
    # rewrite finite decimals to exact fractions before sending to STACK.
    return _DECIMAL_LITERAL.sub(lambda m: f"({Fraction(m.group())})", expr)


def _normalize_student_line(expr: str) -> str:
    # MathLive ascii-math emits spaces before '(' (e.g. "gcd (24,12)") and omits '*'
    # in implicit multiplication (e.g. "3d=9", which Maxima parses as a 3d0 float).
    normalized = re.sub(r"\b(gcd|lcm|sqrt|abs)\s+\(", r"\1(", expr)
    normalized = re.sub(r"(?<![A-Za-z_])(\d+(?:\.\d+)?)(?=[A-Za-z])", r"\1*", normalized)
    return _rewrite_decimals(normalized)


def _stack_expression(problem: str, *, kind: ProblemKind = "equation") -> str:
    expr = _rewrite_decimals(problem)
    if kind == "equation":
        expr = re.sub(r"\bor\b", "nounor", re.sub(r"\band\b", "nounand", expr))
    return expr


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
    unknowns = "[" + ",".join(_extract_variables(problem, kind)) + "]"
    return (
        f" mcdt_sol1:ev(fourier_elim({equations},{unknowns}),simp);"
        f" mcdt_sol:if is(mcdt_sol1=ev({equations},simp)) then ev(solve({equations},{unknowns}),simp) else mcdt_sol1;"
    )


def _question_definition(
    problem: str,
    *,
    kind: ProblemKind = "equation",
    assume_pos: bool = False,
    solve: bool = False,
) -> str:
    solving = ""
    if solve:
        solving = "        truefeedback: 'SOL={#mcdt_sol#}@@'\n        falsefeedback: 'SOL={#mcdt_sol#}@@'\n"
    assumption = "assume_pos" if (kind == "equation" and assume_pos) else "assume_real"
    if kind == "equation":
        fv = _SOLVED_FORM
        node1_test, node1_opt, node1_sans, node1_tans = "AlgEquiv", "", "mcdt_ok", "'true'"
    elif kind == "evaluate":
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
    encoded_lines = [_normalize_student_line(line) for line in (problem, *lines)]
    request_body = {
        "questionDefinition": _question_definition(
            problem, kind=kind, assume_pos=assume_pos, solve=solve
        ),
        "answers": {"ans1": "\n".join(encoded_lines)},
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


def solve_stack_equation(
    problem: str, *, kind: ProblemKind = "equation", assume_pos: bool = False
) -> StackSolve:
    """Ask STACK/Maxima to solve a teacher problem so the teacher can preview it."""
    validate_stack_equation(problem, kind=kind, assume_pos=assume_pos)
    solve = kind != "equation" or not re.search(r"\bor\b", problem)
    payload = _post_stack(
        problem, (), kind=kind, assume_pos=assume_pos, wait_for_slot=True, solve=solve
    )
    check = _parse_grade_response(payload)
    if check.status != "valid":
        return StackSolve("invalid", "unreadable")
    if check.terminal and not (
        kind == "evaluate" and re.search(r"\b(?:gcd|lcm)\s*\(", problem)
    ):
        return StackSolve("invalid", "already_solved")
    found = re.search(r"SOL=(.*?)@@", str((payload.get("prts") or {}).get("prt1", "")), re.DOTALL)
    solution = found.group(1).strip() if found else None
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
    """Check one step appended after ``prior_steps`` from ``problem`` via STACK EquivFirst."""
    try:
        problem = _validate_line(problem, problem=True, kind=kind)
        if not isinstance(prior_steps, Sequence) or isinstance(prior_steps, (str, bytes)):
            raise StackStudentInputError("Prior steps must be a sequence")
        allowed_vars = frozenset(_extract_variables(problem, kind))
        lines = tuple(
            _validate_line(step, kind=kind, allowed_vars=allowed_vars)
            for step in (*prior_steps, current)
        )
        if not lines or len(lines) > MAX_STACK_STEPS:
            raise StackStudentInputError("STACK submissions must contain between 1 and 50 steps")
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
        and re.search(r"\b(?:gcd|lcm)\s*\(", lines[-1])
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
