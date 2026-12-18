"""Local skill, complexity and duplicate checks for batch authoring."""

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
import math
import re

from server.src.modules.mathematics import ProblemKind
from server.src.modules.recommendations.embeddings import extract_structural_features

_TOKEN = re.compile(r"\d+(?:\.\d+)?|[a-zA-Z][a-zA-Z_0-9]*|<=|>=|[^\s]")
_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z_0-9]*$")
_VARIABLE = re.compile(r"[a-zA-Z](?:_[a-zA-Z0-9]+)?$")
_RELATION = {"=", "<", ">", "<=", ">="}
_FACTOR_WITH_VARIABLE = r"(?:@\d+|\([^()]*@\d+[^()]*\))"
_VARIABLE_PRODUCT = re.compile(rf"{_FACTOR_WITH_VARIABLE}\*(?:[-+]?\d+(?:\.\d+)?\*)*{_FACTOR_WITH_VARIABLE}")


@dataclass(frozen=True)
class Structure:
    kind: ProblemKind
    tokens: tuple[str, ...]
    shape: tuple[str, ...]
    numbers: tuple[Decimal, ...]
    features: frozenset[str]
    measures: tuple[int, ...]
    estimate: int


def structure(text: str, kind: ProblemKind) -> Structure:
    tokens = _TOKEN.findall(text)
    variables = {}
    canonical, shape, numbers = [], [], []
    for i, token in enumerate(tokens):
        if token[0].isascii() and token[0].isdigit():
            number = Decimal(token)
            numbers.append(number)
            canonical.append(format(number.normalize(), "f"))
            shape.append("#")
        elif _VARIABLE.fullmatch(token) and token not in ("e", "i") and tokens[i+1:i+2] != ["("]:
            symbol = variables.setdefault(token, f"@{len(variables)}")
            canonical.append(symbol)
            shape.append(symbol)
        else:
            canonical.append(token)
            shape.append(token)

    counts = Counter(tokens)
    binary_terms = sum(
        token in ("+", "-") and i > 0 and tokens[i-1] not in _RELATION | {"(", "[", "{", ",", "*", "/", "^"}
        for i, token in enumerate(tokens)
    )
    features = frozenset(extract_structural_features(text))
    degree = max(
        (int(exponent) for base, op, exponent in zip(shape, tokens[1:], tokens[2:])
         if base.startswith("@") and op == "^" and exponent.isascii() and exponent.isdigit()),
        default=int(bool(variables)),
    )
    relations = sum(counts[op] for op in _RELATION)
    calls = sum(
        bool(_IDENTIFIER.fullmatch(token)) and following == "(" for token, following in zip(tokens, tokens[1:])
    )
    measures = (
        relations, len(variables), degree, binary_terms, counts["*"], counts["/"], calls, counts[","],
        counts["("] - calls, counts["^"],
    )

    if kind == "equation":
        cost = binary_terms + counts["*"] + counts["/"] + calls + measures[8]
        if counts["="] == 1 and degree == 1 and not calls:
            left, right = text.split("=", 1)
            if not binary_terms or (binary_terms <= 2 and counts["*"] == 0 and not measures[8]):
                cost = min(cost, 1)
            if counts["/"] or any(number != number.to_integral_value() for number in numbers):
                cost = max(cost, 2)
            if (re.search(r"\w\s*\*\s*\(", left) and re.search(r"\w\s*\*\s*\(", right)):
                cost = max(cost, 5)
        cost += max(0, relations - 1) * 2 + max(0, degree - 1) + counts["^"]
        if re.fullmatch(r"\d+\*\([a-zA-Z][+-]\d+\)=0", "".join(tokens)):
            cost = 1
        level = 1 + sum(cost >= threshold for threshold in (2, 5, 9, 14))
    elif kind == "prime_factor":
        value = numbers[0] if numbers else 0
        level = 1 + sum(value >= threshold for threshold in (50, 450, 1500, 10000))
    elif kind in ("derivative", "integral"):
        cost = binary_terms + calls + max(0, degree - 1) // 2 + counts["/"] + counts["*"]
        cost += 2 * max(0, calls - 1) + measures[8]
        level = 1 + sum(cost >= threshold for threshold in (1, 4, 7, 11))
    else:
        cost = binary_terms + calls + counts["/"] + counts["*"] + counts["^"] + counts[","] // 2
        if kind == "evaluate" and re.fullmatch(r"\d+/(\d+)[+-]\d+/\1", "".join(tokens)):
            cost = 1
        level = 1 + sum(cost >= threshold for threshold in (2, 5, 8, 12))

    return Structure(kind, tuple(canonical), tuple(shape), tuple(numbers), features, measures, level)


def structural_distance(left: Structure, right: Structure) -> int:
    return 3 * len(left.features ^ right.features) + sum(
        abs(a - b) for a, b in zip(left.measures, right.measures, strict=True)
    )


def cosine(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    if len(left) != len(right):
        return 0.0
    norm = math.hypot(*left) * math.hypot(*right)
    if not norm or not math.isfinite(norm):
        return 0.0
    return math.sumprod(left, right) / norm


def is_duplicate(left: Structure, right: Structure, *, public_similarity: float = 0.0) -> bool:
    if left.kind != right.kind:
        return False
    if left.tokens == right.tokens:
        return True
    if left.shape != right.shape or left.features != right.features:
        return False
    differences = [(a, b) for a, b in zip(left.numbers, right.numbers, strict=True) if a != b]
    if len(differences) != 1:
        return False
    a, b = differences[0]
    return (
        (len(left.numbers) >= 4 and abs(a - b) <= max(a, b) / 10)
        or (public_similarity >= 0.98 and abs(a - b) <= 1)
    )


# Minimum observable traits for the reviewed demo curriculum. STACK separately checks
# syntax and solvability. Unknown skills require a compatible reviewed example.
_SKILL_PATTERNS = {
    "rational-equation": r"/(?:\([^)]*(?:[a-zA-Z]|@)[^)]*\)|[a-zA-Z])",
    "absolute-value-equation": r"\babs\(",
    "inequality-solution-set": r"[<>]",
    "linear-system": r"\s(?:and|or)\s",
    "pythagorean-length": r"\b[a-zA-Z]\^2=\d+\^2\+\d+\^2",
    "arithmetic-sequence-system": r"\bu_1\b.*\s(?:and|or)\s",
    "exponential-equation": r"\d+\^(?:[a-zA-Z]|\([^)]*[a-zA-Z][^)]*\))",
    "logarithmic-equation": r"\b(?:ln|lg|logbase)\(",
    "circle-area": r"\bpi\b.*\^2",
    "arithmetic-sequence-term": r"\bu_n=",
    "greatest-common-divisor": r"\bgcd\(",
    "least-common-multiple": r"\blcm\(",
    "radical-simplification": r"^sqrt\(",
    "radical-rationalization": r"/\(?sqrt\(",
    "radical-combination": r"sqrt\(.*[+-].*sqrt\(",
    "combination-count": r"^(?:binomial|C)\(",
    "factorial-evaluation": r"!$",
    "combination-probability": r"(?:binomial|C)\(.*\)/\(?(?:binomial|C)\(",
    "vector-addition": r"\]\+\[",
    "vector-dot-product": r"\]\.\[",
    "set-union": r"^union\(",
    "set-intersection": r"^intersection\(",
}
_SKILL_KINDS = {
    **dict.fromkeys((
        "linear-equation-balance", "linear-equation-distribution", "linear-equation-both-sides",
        "linear-equation-fractions", "linear-equation-decimals", "linear-equation-solution-cases",
        "quadratic-equation", "rational-equation", "absolute-value-equation", "inequality-solution-set",
        "linear-system", "pythagorean-length", "arithmetic-sequence-system", "exponential-equation",
        "logarithmic-equation",
    ), "equation"),
    **dict.fromkeys((
        "circle-area", "arithmetic-sequence-term", "fraction-arithmetic", "greatest-common-divisor",
        "least-common-multiple", "radical-simplification", "radical-rationalization", "radical-combination",
        "combination-count", "factorial-evaluation", "combination-probability",
    ), "evaluate"),
    "polynomial-expansion": "expand", "polynomial-factorization": "factor",
    "prime-factorization": "prime_factor", "polynomial-derivative": "derivative",
    "product-rule-derivative": "derivative", "polynomial-antiderivative": "integral",
    "trigonometric-antiderivative": "integral", "vector-addition": "vector", "vector-dot-product": "vector",
    "set-union": "set", "set-intersection": "set",
}


def curriculum_kind(skill_key: str) -> ProblemKind | None:
    return _SKILL_KINDS.get(skill_key)


def matches_skill(text: str, parsed: Structure, key: str, *, no_solution: bool) -> bool | None:
    kind = curriculum_kind(key)
    if kind is None:
        return None
    if kind != parsed.kind:
        return False
    tidy = re.sub(r"\s+", "", text)
    relations, variables, degree, additions, _, divisions, calls, _, groups, powers = parsed.measures
    if key.startswith("linear-equation-"):
        if not (relations == 1 and "=" in parsed.tokens and variables == degree == 1 and not calls):
            return False
        left, _, right = "|".join(parsed.tokens).partition("|=|")
        both_sides = "@" in left and "@" in right
        # Only inspect the immediate denominator, not later terms.
        variable_denominator = re.search(r"/(?:[a-zA-Z]|\([^()]*[a-zA-Z][^()]*\))", tidy)
        if variable_denominator or powers or _VARIABLE_PRODUCT.search("".join(parsed.tokens)):
            return False
        match key:
            case "linear-equation-distribution":
                return bool(re.search(r"(?:[\w)]\*|(?:^|[=+-])-)\([^)]*[+-][^)]*\)", tidy))
            case "linear-equation-both-sides":
                return both_sides and not no_solution
            case "linear-equation-fractions":
                return divisions > 0
            case "linear-equation-decimals":
                return bool(re.search(r"\d\.\d", tidy))
            case "linear-equation-solution-cases":
                return both_sides and no_solution
            case _:
                return not (both_sides or divisions or groups)
    if key == "quadratic-equation":
        return relations == 1 and "=" in parsed.tokens and degree == 2 and variables == 1 and not (calls or divisions)
    if key == "fraction-arithmetic":
        return divisions > 0 and not (variables or calls)
    if key == "polynomial-expansion":
        return variables > 0 and groups > 0 and ("*" in parsed.tokens or powers > 0) and not (calls or divisions)
    if key == "polynomial-factorization":
        return variables == 1 and degree >= 2 and additions > 0 and not (calls or divisions or groups)
    if key == "prime-factorization":
        return len(parsed.numbers) == len(parsed.tokens) == 1
    if key in ("polynomial-derivative", "polynomial-antiderivative"):
        return variables == 1 and not (calls or divisions) and not re.search(r"\^\(?[a-zA-Z]", tidy)
    if key == "product-rule-derivative":
        return variables == 1 and bool(re.search(r"(?:[a-zA-Z0-9)]\*(?:sin|cos|tan|ln|exp)\(|\)\*\(?[a-zA-Z])", tidy))
    if key == "trigonometric-antiderivative":
        return bool(re.search(r"\b(?:sin|cos|tan)\(", tidy))
    if key in ("linear-system", "arithmetic-sequence-system"):
        return relations >= 2 and variables >= 2 and degree == 1 and not calls and bool(
            re.search(_SKILL_PATTERNS[key], text)
        ) and (key == "arithmetic-sequence-system" or "u_1" not in text)
    if key == "combination-count":
        return calls == 1 and not (divisions or additions) and bool(re.search(_SKILL_PATTERNS[key], tidy))
    if key == "radical-simplification":
        return calls == 1 and not divisions and bool(re.search(r"^sqrt\([0-9]+\)$", tidy))
    if key == "rational-equation":
        return relations == 1 and "=" in parsed.tokens and bool(re.search(_SKILL_PATTERNS[key], tidy))
    return bool(re.search(_SKILL_PATTERNS[key], tidy))
