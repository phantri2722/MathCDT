"""Aliases and free-text redaction shared by staff batch authoring."""

import re
import unicodedata

_EMAIL = re.compile(
    r"[\w.!#$%&\x27*+/=?^\x60{|}~-]+\s*(?:@|\[at\]|\(at\))\s*[\w.-]+(?:\s*(?:\[dot\]|\(dot\))\s*[\w.-]+)*",
    re.IGNORECASE,
)
_ACCOUNT_ID = re.compile(
    r"\b(?:student[_ ]?id|account[_ ]?id|mã học sinh|mã hs|học sinh(?=\s*#))\s*[:#=]?\s*(\d+)", re.IGNORECASE,
)
_CHAT_STUDENT_ID = re.compile(
    r"\bhọc sinh\s+(\d+)(?!\d|\s+(?:bài|ô|lượt|mức|câu)\b)", re.IGNORECASE,
)
_CONTACT = re.compile(r"https?://\S+|(?<![\w-])(?:\+?\d[ .-]?){9,15}(?!\w)", re.IGNORECASE)
_LABELLED_NAME = re.compile(
    r"\b(?:tên học sinh|họ và tên|tên giáo viên|học sinh tên)\s*[:=]?\s*([^\n,;.]+)", re.IGNORECASE,
)
_CHAT_BLOCK = re.compile(
    r"```[\s\S]*?(?:```|\Z)|\b"
    r"(?:tutor(?: transcript)?|transcript tutor|trợ giảng|assistant|phản hồi (?:tutor|stack)"
    r"|(?:các )?bước giải|lời giải|bước \d+)\s*:[\s\S]*",
    re.IGNORECASE,
)
_ROW_ID = re.compile(r"(?<!\w)[1-9][0-9]{0,18}:[1-3](?!\w)")
_CHAT_EXPR = r"[+-]?[\dA-Za-z().]+(?:\s*[+*/^-]\s*[+-]?[\dA-Za-z().]+)*"
_CHAT_MATH = re.compile(rf"(?<!\w){_CHAT_EXPR}\s*[=<>]+\s*{_CHAT_EXPR}(?!\w)")
_HIDDEN = "[định danh đã ẩn]"


def load_identities(cursor, actor_id: int, aliases: dict[int, str]) -> dict[str, str]:
    cursor.execute(
        "select id, email from accounts where id = %s or (role = 'student' and id = any(%s))",
        (actor_id, list(aliases)),
    )
    return {row["email"]: aliases.get(row["id"], "GV") for row in cursor.fetchall()}


def _normalized(text: str) -> str:
    return "".join(
        char for char in unicodedata.normalize("NFKC", text) if unicodedata.category(char) not in ("Cf", "Cs")
    )


def _fold_accents(text: str) -> str:
    return "".join(
        unicodedata.normalize("NFD", char)[0] for char in text.translate(str.maketrans("đĐ", "dD"))
    )


def redact(text: str, identities: dict[str, str]) -> str:
    normalized_identities = {email.lower(): alias for email, alias in identities.items()}

    def email_alias(match):
        address = re.sub(r"\s*(?:\[at\]|\(at\)|@)\s*", "@", match[0], flags=re.IGNORECASE)
        address = re.sub(r"\s*(?:\[dot\]|\(dot\))\s*", ".", address, flags=re.IGNORECASE)
        return normalized_identities.get(address.rstrip(".").lower(), _HIDDEN)

    cleaned = _EMAIL.sub(email_alias, _normalized(text))
    for email, alias in identities.items():
        parts = re.findall(r"[^\W\d_]{2,}", _fold_accents(email.partition("@")[0]))
        if len(parts) < 2:
            continue
        for name in (parts, parts[::-1]):
            pattern = r"\b" + r"[. _-]+".join(map(re.escape, name)) + r"\b"
            if len(name) == 2:
                pattern = rf"\b{re.escape(name[0])}[. _-]+(?:[^\W\d_]+ +){{0,2}}{re.escape(name[1])}\b"
            matches = list(re.finditer(pattern, _fold_accents(cleaned), flags=re.IGNORECASE))
            for match in reversed(matches):
                cleaned = cleaned[:match.start()] + alias + cleaned[match.end():]
    aliases = set(identities.values())

    def labelled_name(match):
        tokens = match[1].split()
        if not tokens or tokens[0] not in aliases:
            return _HIDDEN
        # After a known alias, still hide any further capitalised names (e.g. an unselected student).
        kept, hiding = [], False
        for token in tokens:
            if token in aliases or not token[:1].isupper():
                kept.append(token)
                hiding = False
            elif not hiding:
                kept.append(_HIDDEN)
                hiding = True
        return " ".join(kept)

    cleaned = _LABELLED_NAME.sub(labelled_name, cleaned)
    cleaned = _ACCOUNT_ID.sub(_HIDDEN, cleaned)
    return _CONTACT.sub(_HIDDEN, cleaned).strip()


def redact_chat(text, identities, student_aliases, row_aliases) -> str:
    text = _CHAT_BLOCK.sub(" ", _normalized(text))
    text = _ROW_ID.sub(lambda match: row_aliases.get(match[0], _HIDDEN), text)

    def student_alias(match):
        return student_aliases.get(int(match[1]), _HIDDEN) if len(match[1]) <= 19 else _HIDDEN

    text = _CHAT_STUDENT_ID.sub(student_alias, _ACCOUNT_ID.sub(student_alias, text))
    text = redact(text, identities)
    names = {}
    for email, alias in identities.items():
        for name in re.findall(r"[^\W\d_]{2,}", _fold_accents(email.partition("@")[0]).lower()):
            if names.setdefault(name, alias) != alias:
                names[name] = _HIDDEN
    folded = _fold_accents(text)
    matches = list(re.finditer(r"\b(?:cho|cua|em|ban|hoc sinh|thay|co)\s+(?!(?:cho|cua|em|ban|hoc|sinh|thay|co)\b)([a-z]{2,})\b", folded, flags=re.IGNORECASE))
    for match in reversed(matches):
        if alias := names.get(match[1].lower()):
            start, end = match.span(1)
            text = text[:start] + alias + text[end:]
    if any(char in text for char in "=<>"):
        text = _CHAT_MATH.sub("[biểu thức đã ẩn]", text)
    return " ".join(text.split())
