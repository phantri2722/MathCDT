"""Narrow reviewed signatures for two-step linear equations."""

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
