"""Versioned evidence signatures over checked, observable work."""

from dataclasses import dataclass
from functools import cache
import json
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
