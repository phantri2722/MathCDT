"""Versioned evidence signatures over checked, observable work."""

from dataclasses import dataclass
from functools import cache
import json
import math
from pathlib import Path
import re


SKILL_KEY = "linear-equation-balance"
ERROR_KEY = "wrong-sign-constant-transfer"
STRATEGY_KEY = "isolate-variable-term-first"

_TERM = r"(?P<coefficient>[+-]?(?:[0-9]{1,6}\*?)?)x"
_ORIGINAL = re.compile(_TERM + r"(?P<constant>[+-][0-9]{1,6})=(?P<right>[+-]?[0-9]{1,6})")
_ISOLATED = re.compile(_TERM + r"=(?P<right>[+-]?[0-9]{1,6})")


def _parse(pattern, equation):
    if len(equation) > 200:
        return None
    match = pattern.fullmatch(re.sub(r"[ \t]*([=+*\-])[ \t]*", r"\1", equation.strip(" \t")))
    if match is None:
        return None
    fields = match.groupdict()
    coefficient = fields["coefficient"].rstrip("*")
    coefficient = int(coefficient) if coefficient not in ("", "+", "-") else (-1 if coefficient == "-" else 1)
    return coefficient, int(fields.get("constant", 0)), int(fields["right"])


def _transition(original, predecessor, submitted):
    source = _parse(_ORIGINAL, original)
    target = _parse(_ISOLATED, submitted)
    if source is None or target is None or source != _parse(_ORIGINAL, predecessor):
        return None
    coefficient, constant, right = source
    if coefficient and constant and coefficient == target[0]:
        return constant, right, target[2]
    return None


def match_error(original, predecessor, submitted, outcome, *, first_step):
    if outcome != "invalid" or not first_step:
        return None
    match = _transition(original, predecessor, submitted)
    if match and match[2] == match[1] + match[0]:
        return SKILL_KEY, ERROR_KEY, 1
    return None


def match_strategies(original, valid_prefix):
    if not valid_prefix:
        return ()
    step, check = valid_prefix[0]
    if check.outcome == "valid":
        match = _transition(original, original, step.equation_text)
        if match and match[2] == match[1] - match[0]:
            return ((SKILL_KEY, STRATEGY_KEY, check.id),)
    return ()


def supports_strategy(original):
    source = _parse(_ORIGINAL, original)
    return bool(source and source[0] and source[1])


@dataclass(frozen=True)
class CheckedTransition:
    kind: str
    assume_pos: bool
    original: str
    prior: tuple[str, ...]
    submitted: str
    outcome: str


@dataclass(frozen=True)
class Signature:
    skill_key: str
    kind: str
    original: str
    pattern_key: str
    label_vi: str
    explanation_vi: str
    invalid_answer: str
    valid_answer: str
    assume_pos: bool = False
    prior: tuple[str, ...] = ()
    strategy_key: str | None = None
    strategy_note: str | None = None
    revision: int = 1

    @property
    def identity(self):
        return self.skill_key, self.pattern_key, self.revision


@cache
def signatures():
    path = Path(__file__).with_name("signatures.json")
    return tuple(Signature(**raw) for raw in json.loads(path.read_text(encoding="utf-8")))


@cache
def _signatures_for(kind, assume_pos, skill_key):
    return tuple(row for row in signatures()
                 if (row.kind, row.assume_pos, row.skill_key) == (kind, assume_pos, skill_key))


def _tokens(text):
    return tuple(re.findall(r"[A-Za-z_][A-Za-z_0-9]*|[0-9]+(?:\.[0-9]+)?|\S", text))


def _same_work(signature, transition):
    return (
        _tokens(signature.original) == _tokens(transition.original)
        and tuple(map(_tokens, signature.prior)) == tuple(map(_tokens, transition.prior))
    )


def _compact(text):
    return re.sub(r"\s+", "", text)


def _match_distribution(orig, sub, active_patterns):
    m_orig = re.fullmatch(r"([+-]?[0-9]{1,6})\*?\(x([+-][0-9]{1,6})\)=([+-]?[0-9]{1,6})", orig)
    m_sub = re.fullmatch(r"([+-]?[0-9]{1,6})\*?x([+-][0-9]{1,6})=([+-]?[0-9]{1,6})", sub)
    if not m_orig or not m_sub:
        return None
    a, b, c = map(int, m_orig.groups())
    sa, sb, sc = map(int, m_sub.groups())
    if a not in (0, 1) and b != 0 and (sa, sb, sc) == (a, b, c):
        if a < 0 and ("linear-equation-distribution", "negative-distribution-unscaled-constant", 1) in active_patterns:
            return ("linear-equation-distribution", "negative-distribution-unscaled-constant", 1)
        if ("linear-equation-distribution", "linear-equation-distribution-reviewed-error", 1) in active_patterns:
            return ("linear-equation-distribution", "linear-equation-distribution-reviewed-error", 1)
    return None


def _match_both_sides(orig, sub, active_patterns):
    m_orig = re.fullmatch(r"([+-]?[0-9]{1,6})\*?x([+-][0-9]{1,6})=([+-]?[0-9]{1,6})\*?x([+-][0-9]{1,6})", orig)
    m_sub = re.fullmatch(r"([+-]?[0-9]{1,6})\*?x=([+-]?[0-9]{1,6})", sub)
    if not m_orig or not m_sub:
        return None
    a, b, c, d = map(int, m_orig.groups())
    sa, sr = map(int, m_sub.groups())
    if c != 0 and sa == a + c and sr == d - b:
        for pat in ("linear-equation-both-sides-reviewed-error", "both-sides-added-instead-of-subtracted"):
            ident = ("linear-equation-both-sides", pat, 1)
            if ident in active_patterns:
                return ident
    return None


def _match_quadratic(orig, sub):
    m_orig = re.fullmatch(r"x\^2-([0-9]{1,6})=0", orig)
    if not m_orig:
        return None
    k = int(m_orig.group(1))
    if k <= 0:
        return None
    r = math.isqrt(k)
    expected = {f"x=sqrt({k})"}
    if r * r == k:
        expected.add(f"x={r}")
    if sub in expected:
        return ("quadratic-equation", "quadratic-equation-reviewed-error", 1)
    return None


def _match_fraction(orig, sub):
    m_orig = re.fullmatch(r"([0-9]{1,4})/([0-9]{1,4})\+([0-9]{1,4})/([0-9]{1,4})", orig)
    m_sub = re.fullmatch(r"([0-9]{1,5})/([0-9]{1,5})", sub)
    if not m_orig or not m_sub:
        return None
    a, b, c, d = map(int, m_orig.groups())
    sn, sd = map(int, m_sub.groups())
    if b != d and sn == a + c and sd == b + d:
        return ("fraction-arithmetic", "fraction-arithmetic-reviewed-error", 1)
    return None


def _match_radical_comb(orig, sub):
    m_orig = re.fullmatch(r"sqrt\(([0-9]{1,6})\)\+sqrt\(([0-9]{1,6})\)", orig)
    m_sub = re.fullmatch(r"sqrt\(([0-9]{1,6})\)", sub)
    if m_orig and m_sub and int(m_sub.group(1)) == int(m_orig.group(1)) + int(m_orig.group(2)):
        return ("radical-combination", "radical-combination-reviewed-error", 1)
    return None


def _match_expand_square(orig, sub):
    m_orig = re.fullmatch(r"\(x([+-][0-9]{1,6})\)\^2", orig)
    m_sub = re.fullmatch(r"x\^2\+([0-9]{1,12})", sub)
    if m_orig and m_sub:
        b = int(m_orig.group(1))
        if b != 0 and int(m_sub.group(1)) == b * b:
            return ("polynomial-expansion", "expand-square-missing-cross-term", 1)
    return None


def _match_factor_diff_sq(orig, sub):
    m_orig = re.fullmatch(r"x\^2-([0-9]{1,6})", orig)
    m_sub = re.fullmatch(r"\(x-([0-9]{1,6})\)\^2", sub)
    if m_orig and m_sub:
        k, b = int(m_orig.group(1)), int(m_sub.group(1))
        if b > 0 and b * b == k:
            return ("polynomial-factorization", "factor-difference-as-square", 1)
    return None


def _match_derivative(orig, sub):
    m_orig = re.fullmatch(r"x\^([2-9])\+([0-9]{1,4})\*?x\^2", orig)
    m_sub = re.fullmatch(r"x\^([1-8])\+([0-9]{1,5})\*?x", sub)
    if m_orig and m_sub:
        n, a = int(m_orig.group(1)), int(m_orig.group(2))
        sn, sa = int(m_sub.group(1)), int(m_sub.group(2))
        if sn == n - 1 and sa == 2 * a:
            return ("polynomial-derivative", "polynomial-derivative-reviewed-error", 1)
    return None


def _match_antiderivative(orig, sub):
    m_orig = re.fullmatch(r"x\^([1-9])", orig)
    m_sub = re.fullmatch(r"x\^([0-9]{1,2})\+c", sub)
    if m_orig and m_sub and int(m_sub.group(1)) == int(m_orig.group(1)) + 1:
        return ("polynomial-antiderivative", "polynomial-antiderivative-reviewed-error", 1)
    return None


def _match_vector_add(orig, sub):
    m_orig = re.fullmatch(r"\[([+-]?[0-9]{1,6}),([+-]?[0-9]{1,6})\]\+\[([+-]?[0-9]{1,6}),([+-]?[0-9]{1,6})\]", orig)
    m_sub = re.fullmatch(r"\[([+-]?[0-9]{1,6}),([+-]?[0-9]{1,6})\]", sub)
    if not m_orig or not m_sub:
        return None
    x1, y1, x2, y2 = map(int, m_orig.groups())
    sx, sy = map(int, m_sub.groups())
    if sx == x1 + x2 and (y1 < 0 or y2 < 0) and sy == abs(y1) + abs(y2) and sy != y1 + y2:
        return ("vector-addition", "vector-addition-reviewed-error", 1)
    return None


def _parse_int_set(text):
    m = re.fullmatch(r"\{([0-9,+-]*)\}", text)
    if not m:
        return None
    body = m.group(1)
    if not body:
        return frozenset()
    parts = body.split(",")
    if any(not re.fullmatch(r"[+-]?[0-9]{1,6}", p) for p in parts):
        return None
    return frozenset(int(p) for p in parts)


def _match_set_op(orig, sub):
    m_orig = re.fullmatch(r"(union|intersection)\((\{[^}]*\}),(\{[^}]*\})\)", orig)
    if not m_orig:
        return None
    op, raw_a, raw_b = m_orig.groups()
    a, b, s = _parse_int_set(raw_a), _parse_int_set(raw_b), _parse_int_set(sub)
    if a is None or b is None or s is None or (a | b) == (a & b):
        return None
    if op == "union" and s == (a & b):
        return ("set-union", "set-union-reviewed-error", 1)
    if op == "intersection" and s == (a | b):
        return ("set-intersection", "set-intersection-reviewed-error", 1)
    return None


def _structural_match(transition, active_patterns):
    if transition.prior or len(transition.original) > 200 or len(transition.submitted) > 200:
        return ()
    orig = _compact(transition.original)
    sub = _compact(transition.submitted)
    found = []
    if (transition.kind, transition.assume_pos) == ("equation", False):
        for fn in (
            lambda: _match_distribution(orig, sub, active_patterns),
            lambda: _match_both_sides(orig, sub, active_patterns),
            lambda: _match_quadratic(orig, sub),
        ):
            hit = fn()
            if hit and hit in active_patterns:
                found.append(hit)
    elif (transition.kind, transition.assume_pos) == ("evaluate", False):
        for fn in (_match_fraction, _match_radical_comb):
            hit = fn(orig, sub)
            if hit and hit in active_patterns:
                found.append(hit)
    elif (transition.kind, transition.assume_pos) == ("expand", False):
        hit = _match_expand_square(orig, sub)
        if hit and hit in active_patterns:
            found.append(hit)
    elif (transition.kind, transition.assume_pos) == ("factor", False):
        hit = _match_factor_diff_sq(orig, sub)
        if hit and hit in active_patterns:
            found.append(hit)
    elif (transition.kind, transition.assume_pos) == ("derivative", False):
        hit = _match_derivative(orig, sub)
        if hit and hit in active_patterns:
            found.append(hit)
    elif (transition.kind, transition.assume_pos) == ("integral", False):
        hit = _match_antiderivative(orig, sub)
        if hit and hit in active_patterns:
            found.append(hit)
    elif (transition.kind, transition.assume_pos) == ("vector", False):
        hit = _match_vector_add(orig, sub)
        if hit and hit in active_patterns:
            found.append(hit)
    elif (transition.kind, transition.assume_pos) == ("set", False):
        hit = _match_set_op(orig, sub)
        if hit and hit in active_patterns:
            found.append(hit)
    return tuple(found)


def diagnose_transition(transition, active_patterns):
    if transition.outcome != "invalid":
        return None
    candidates = set()
    if (transition.kind, transition.assume_pos) == ("equation", False):
        linear = match_error(
            transition.original, transition.prior[-1] if transition.prior else transition.original,
            transition.submitted, transition.outcome, first_step=not transition.prior,
        )
        if linear in active_patterns:
            candidates.add(linear)
    candidates.update(_structural_match(transition, active_patterns))
    for skill, pattern, revision in active_patterns:
        for signature in _signatures_for(transition.kind, transition.assume_pos, skill):
            if signature.identity == (skill, pattern, revision) and _same_work(signature, transition):
                if _tokens(signature.invalid_answer) == _tokens(transition.submitted):
                    candidates.add(signature.identity)
    return next(iter(candidates)) if len(candidates) == 1 else None


def observed_strategies(attempt, valid_prefix):
    skills = {skill.key for skill in attempt.metadata.skills}
    found = {}
    if SKILL_KEY in skills and (attempt.problem_kind, attempt.assume_pos) == ("equation", False):
        for skill, strategy, check_id in match_strategies(attempt.original_equation, valid_prefix):
            found[(skill, strategy)] = check_id
    prior = []
    for step, check in valid_prefix:
        transition = CheckedTransition(
            attempt.problem_kind, attempt.assume_pos, attempt.original_equation,
            tuple(prior), step.equation_text, check.outcome,
        )
        for skill in skills:
            for signature in _signatures_for(attempt.problem_kind, attempt.assume_pos, skill):
                if signature.strategy_key and _same_work(signature, transition):
                    if _tokens(signature.valid_answer) == _tokens(transition.submitted):
                        found.setdefault((skill, signature.strategy_key), check.id)
        prior.append(step.equation_text)
    return found


def strategy_notes(attempt):
    notes = {}
    for skill in attempt.metadata.skills:
        for signature in _signatures_for(attempt.problem_kind, attempt.assume_pos, skill.key):
            if signature.strategy_key and signature.strategy_note:
                notes[(skill.key, signature.strategy_key)] = signature.strategy_note
        if (skill.key, attempt.problem_kind, attempt.assume_pos) == (SKILL_KEY, "equation", False):
            if supports_strategy(attempt.original_equation):
                notes[(SKILL_KEY, STRATEGY_KEY)] = "Trong bài trước cùng kỹ năng, học sinh đã tách hạng tử chứa ẩn trước."
    return notes
