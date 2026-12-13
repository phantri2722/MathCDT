"""Synchronous STACK REST adapter for free-form equation exercises (stack_v1).

Set ``STACK_API_URL`` to the trusted STACK REST ``/grade`` endpoint.
"""

from collections.abc import Sequence
from dataclasses import dataclass
import os
import re
import threading
from typing import Literal

import httpx

CheckStatus = Literal["valid", "invalid", "unsupported", "check_failed"]


STACK_VERSION = "stack_v1"
MAX_STACK_EQUATION_CHARS = 200
MAX_STACK_NUMBER_DIGITS = 6
MAX_STACK_EXPONENT = 10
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


_TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)?|[A-Za-z_][A-Za-z_0-9]*|<=|>=|[=<>+\-*/^()]")
_RELATIONS = ("=", "<", ">", "<=", ">=")
_LEARNER_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
_LEARNER_IDENTIFIERS = frozenset({"x", "y", "sqrt", "abs", "and", "or"})


def validate_stack_equation(equation) -> None:
    """Allowlist for the teacher's problem, the only teacher text that reaches STACK.

    Raises StackConfigurationError with a short reason for the teacher.
    """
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

    after_operand = False
    exponent_next = after_exponent = False
    function = None
    frames = []  # per open parenthesis: [is_sqrt, contains a variable]
    clause_relations = variables = powers = 0
    previous = None
    star = ("Write * between factors, for example 2*x instead of 2x", "implicit_multiplication")
    for token in tokens:
        chained, after_exponent = after_exponent, False
        if exponent_next:
            if not token.isdigit() or int(token) > MAX_STACK_EXPONENT:
                raise StackConfigurationError(
                    f"An exponent must be a whole number from 0 to {MAX_STACK_EXPONENT}",
                    "exponent",
                    max=MAX_STACK_EXPONENT,
                )
            exponent_next, after_exponent, after_operand = False, True, True
        elif function:
            if token != "(":
                raise StackConfigurationError(
                    f"{function} must be followed by (", "function_paren", name=function
                )
            frames.append([function == "sqrt", False])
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
        elif token in ("x", "y"):
            if after_operand:
                raise StackConfigurationError(*star)
            for frame in frames:
                frame[1] = True
            variables += 1
            after_operand = True
        elif token in ("sqrt", "abs"):
            if after_operand:
                raise StackConfigurationError(*star)
            function = token
        elif token in ("and", "or"):
            if not after_operand or frames or clause_relations != 1:
                raise StackConfigurationError(
                    f"Use {token} only between complete relations such as x+y=3 {token} x-y=1",
                    "connective",
                    token=token,
                )
            clause_relations, after_operand = 0, False
        elif token[0].isalpha() or token[0] == "_":
            name = repr(token[:20])
            raise StackConfigurationError(
                f"The name {name} is not allowed; use only x and y and write * for multiplication",
                "name_not_allowed",
                token=name,
            )
        elif token == "(":
            if after_operand:
                raise StackConfigurationError(*star)
            frames.append([False, False])
        elif token == ")":
            if not after_operand or not frames:
                raise StackConfigurationError("Parentheses are not balanced", "parentheses")
            if frames.pop() == [True, True]:
                raise StackConfigurationError(
                    "Square roots of an expression with a variable are not supported",
                    "sqrt_variable",
                )
        elif token in _RELATIONS:
            if not after_operand or frames or clause_relations:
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
    if not after_operand or clause_relations != 1:
        raise StackConfigurationError(
            "Each part needs exactly one relation and complete sides", "relation"
        )
    if not variables:
        raise StackConfigurationError("The equation must contain x or y", "no_variable")


def _validate_line(line, *, problem: bool = False) -> str:
    if (
        not isinstance(line, str)
        or not line.strip()
        or len(line) > MAX_STACK_LINE_CHARS
        or any(separator in line for separator in _LINE_SEPARATORS)
        or any(ord(character) < 32 or ord(character) == 127 for character in line)
    ):
        error = StackConfigurationError if problem else StackStudentInputError
        raise error("Each STACK answer must be one non-empty bounded line")
    if not problem and (
        "%" in line or not _LEARNER_IDENTIFIERS.issuperset(_LEARNER_IDENTIFIER.findall(line))
    ):
        raise StackStudentInputError("STACK answers may only use x, y, sqrt, abs, and, or")
    return line


_EXPONENT = re.compile(r"\s*(?:(\d+)|\(\s*(\d+)\s*\))(?![\d.])")
MAX_LEARNER_POWER = 10
MAX_LEARNER_POWER_DEPTH = 2
MAX_LEARNER_DIGITS = 20


def _check_learner_cost(line: str, problem: str) -> None:
    """Reject input Maxima can make arbitrarily expensive (huge powers, factorials, bignums)."""
    if line.replace(" ", "") == problem.replace(" ", ""):
        return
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
            if not match or int(match[1] or match[2]) > MAX_LEARNER_POWER or re.match(r"\s*\^", line[match.end():]):
                raise error
            depth = after_group[0] + 1
            effective = max(int(match[1] or match[2]), 1) * max(after_group[1], 1)
            if depth > MAX_LEARNER_POWER_DEPTH or effective > MAX_LEARNER_POWER:
                raise error
            groups[-1] = tuple(map(max, groups[-1], (depth, effective)))
            i = match.end()
            after_group = (0, 0)
            continue
        if char != " ":
            after_group = (0, 0)
        i += 1


_SOLVED_FORM = (
    "vs:listofvars(first(ta)); lo:[op(p nounor q),op(p nounand q)]; "
    "rc(e):=is(listofvars(e)=[]) and freeof(%i,e) and freeof(inf,e) and freeof(minf,e) and "
    "freeof(infinity,e) and freeof(und,e) and freeof(ind,e) and is(ev(imagpart(rectform(e)),simp)=0); "
    'leaf(e):=not atom(e) and member(op(e),["=","<",">","<=",">="]) and '
    '((member(lhs(e),vs) and rc(rhs(e))) or (op(e)#"=" and member(rhs(e),vs) and rc(lhs(e)))); '
    'sa:last(ans1); L:flatten([subst("[",lo[2],subst("[",lo[1],sa))]); ok:every(leaf,L);'
)


def _stack_expression(problem: str) -> str:
    return re.sub(r"\bor\b", "nounor", re.sub(r"\band\b", "nounand", problem))


def _solve_statements(problem: str) -> str:
    equations = "[" + ",".join(part.strip() for part in re.split(r"\band\b", problem)) + "]"
    unknowns = "[" + ",".join(v for v in "xy" if re.search(rf"\b{v}\b", problem)) + "]"
    return (
        f" sol1:ev(fourier_elim({equations},{unknowns}),simp);"
        f" sol:if is(sol1=ev({equations},simp)) then ev(solve({equations},{unknowns}),simp) else sol1;"
    )


def _question_definition(problem: str, *, solve: bool = False) -> str:
    solving = ""
    if solve:
        solving = "        truefeedback: 'SOL={#sol#}@@'\n        falsefeedback: 'SOL={#sol#}@@'\n"
    return f"""name: MathCDT STACK checker
questiontext: '[[input:ans1]] [[validation:ans1]]'
questionvariables: 'ta:[{_stack_expression(problem)}];{_solve_statements(problem) if solve else ""}'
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
    options: 'firstline,assume_real'
prt:
  - name: prt1
    autosimplify: '0'
    feedbackvariables: '{_SOLVED_FORM}'
    node:
      - name: '0'
        answertest: EquivFirst
        testoptions: assume_real
        sans: ans1
        tans: ta
        quiet: '0'
        truescore: '0'
        truenextnode: '1'
        falsescore: '0'
        trueanswernote: chain-valid
        falseanswernote: chain-invalid
      - name: '1'
        answertest: AlgEquiv
        sans: ok
        tans: 'true'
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
    problem: str, lines: tuple[str, ...], *, wait_for_slot: bool, solve: bool = False
) -> dict:
    validate_stack_equation(problem)
    url = (os.getenv("STACK_API_URL") or "").strip()
    if not url:
        raise StackTechnicalError("STACK endpoint is not configured")
    request_body = {
        "questionDefinition": _question_definition(problem, solve=solve),
        "answers": {"ans1": "\n".join((problem, *lines))},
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


def _solved_piece(piece: str) -> bool:
    return len(re.findall(r"\b[xy]\b", piece)) == 1 and bool(
        re.match(r"\s*[xy]\s*(?:<=|>=|=|<|>)", piece)
        or re.search(r"(?:<=|>=|=|<|>)\s*[xy]\s*$", piece)
    )


def solve_stack_equation(problem: str) -> StackSolve:
    """Ask STACK/Maxima to solve a teacher problem so the teacher can preview it."""
    validate_stack_equation(problem)
    solve = not re.search(r"\bor\b", problem)
    payload = _post_stack(problem, (), wait_for_slot=True, solve=solve)
    check = _parse_grade_response(payload)
    if check.status != "valid":
        return StackSolve("invalid", "unreadable")
    if check.terminal:
        return StackSolve("invalid", "already_solved")
    found = re.search(r"SOL=(.*?)@@", str((payload.get("prts") or {}).get("prt1", "")), re.DOTALL)
    solution = found.group(1).strip() if found else None
    unsolved = StackSolve("unsolved", "unsolved")
    if not solution:
        return unsolved
    if solution == "universalset":
        return StackSolve("invalid", "identity")
    if solution in ("emptyset", "[]"):
        return StackSolve("no_real_solution", "no_real_solution", solution)
    pieces = [p for p in re.split(r",|\bor\b|\band\b|[\[\]{}]", solution) if p.strip()]
    if not all(_solved_piece(piece) for piece in pieces):
        return unsolved
    if all("%i" in piece for piece in pieces):
        return StackSolve("no_real_solution", "no_real_solution", solution)
    return StackSolve("ok", None, solution)


def check_stack_step(problem: str, prior_steps: Sequence[str], current: str) -> StackCheck:
    """Check one step appended after ``prior_steps`` from ``problem`` via STACK EquivFirst."""
    try:
        problem = _validate_line(problem, problem=True)
        if not isinstance(prior_steps, Sequence) or isinstance(prior_steps, (str, bytes)):
            raise StackStudentInputError("Prior steps must be a sequence")
        lines = tuple(_validate_line(step) for step in (*prior_steps, current))
        if not lines or len(lines) > MAX_STACK_STEPS:
            raise StackStudentInputError("STACK submissions must contain between 1 and 50 steps")
        for line in lines:
            _check_learner_cost(line, problem)
        if len(problem) + sum(len(line) for line in lines) + len(lines) > MAX_STACK_ANSWER_CHARS:
            raise StackStudentInputError("STACK answer is too large")
    except StackStudentInputError:
        return StackCheck("unsupported")
    return _parse_grade_response(_post_stack(problem, lines, wait_for_slot=False))


def stack_feedback(status: CheckStatus) -> str:
    messages = {
        "valid": "Bước biến đổi hợp lệ.",
        "invalid": "Bước biến đổi chưa đúng.",
        "unsupported": "Chưa thể kiểm tra đầu vào này.",
        "check_failed": "Hiện chưa thể kiểm tra do lỗi kỹ thuật. Vui lòng thử lại.",
    }
    return messages[status]
