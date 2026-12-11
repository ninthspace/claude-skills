"""`.env` parsing and line-level rewriting, following phpdotenv v5 (FR5)."""

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

_ASSIGNMENT = re.compile(r"[ \t]*(export[ \t]+)?([A-Za-z_][A-Za-z0-9_.]*)[ \t]*=[ \t]*")
_DOUBLE_ESCAPES = {'"': '"', "\\": "\\", "$": "$", "f": "\f", "n": "\n",
                   "r": "\r", "t": "\t", "v": "\v"}


class RewriteRefused(Exception):
    """A key `rewrite` will not change; the message names the key, never its value."""

    def __init__(self, key: str, reason: str):
        super().__init__("{} {}".format(key, reason))
        self.key = key


@dataclass
class Entry:
    value: str
    quote: str
    comment: Optional[str]
    line: int
    duplicate: bool = False
    multiline: bool = False
    raw: str = ""
    start: int = 0
    end: int = 0


def _line_end(text: str, pos: int) -> int:
    """Offset of the line ending (or end of text) at or after `pos`."""
    match = re.compile(r"\r\n|\n|\r").search(text, pos)
    return match.start() if match else len(text)


def _next_line(text: str, pos: int) -> int:
    end = _line_end(text, pos)
    if text.startswith("\r\n", end):
        return end + 2
    return min(end + 1, len(text))


def _scan(text: str) -> List[Tuple[str, Entry]]:
    """Every definition in order, with its value's span in `text`."""
    found = []
    pos = 0
    line = 1
    while pos < len(text):
        match = _ASSIGNMENT.match(text, pos)
        if not match or match.end() > _line_end(text, pos):
            nxt = _next_line(text, pos)
            line += 1
            pos = nxt
            continue
        key = match.group(2)
        start = match.end()
        first = text[start:start + 1]
        if first in ("'", '"'):
            end = _closing_quote(text, start)
            if end is None:
                # Unterminated quote: take the rest of the line as an unquoted value.
                end = _line_end(text, start)
                entry = Entry(text[start:end].rstrip(), "none", None, line,
                              raw=text[start:end].rstrip(), start=start)
                entry.end = start + len(entry.raw)
            else:
                raw = text[start + 1:end]
                quote = "single" if first == "'" else "double"
                value = raw if quote == "single" else _unescape(raw)
                entry = Entry(value, quote, None, line, raw=raw, start=start, end=end + 1,
                              multiline=bool(re.search(r"[\r\n]", raw)))
        else:
            eol = _line_end(text, start)
            hash_at = text.find("#", start, eol)
            stop = eol if hash_at < 0 else hash_at
            raw = text[start:stop].rstrip(" \t")
            entry = Entry(raw, "none", None, line, raw=raw, start=start, end=start + len(raw))
        eol = _line_end(text, entry.end)
        tail = text[entry.end:eol]
        stripped = tail.lstrip(" \t")
        if stripped.startswith("#"):
            entry.comment = stripped
        found.append((key, entry))
        line += len(re.findall(r"\r\n|\n|\r", text[pos:eol])) + 1
        pos = _next_line(text, eol) if eol < len(text) else len(text)
    return found


def _closing_quote(text: str, start: int) -> Optional[int]:
    quote = text[start]
    i = start + 1
    while i < len(text):
        char = text[i]
        if char == "\\" and quote == '"':
            i += 2
            continue
        if char == quote:
            return i
        i += 1
    return None


def _unescape(raw: str) -> str:
    return re.sub(r"\\(.)", lambda m: _DOUBLE_ESCAPES.get(m.group(1), m.group(0)), raw,
                  flags=re.DOTALL)


def parse(text: str) -> Dict[str, Entry]:
    """Each key defined in `text` mapped to its entry; a key defined twice is marked."""
    result = {}
    for key, entry in _scan(text):
        if key in result:
            result[key].duplicate = True
            continue
        result[key] = entry
    return result


def _format(new: str, quote: str) -> str:
    if quote == "single" and "'" not in new:
        return "'{}'".format(new)
    if quote == "none" and not re.search(r"[\s#'\"\\$]", new):
        return new
    return '"{}"'.format(re.sub(r'(["\\$])', r"\\\1", new))


def rewrite(text: str, changes: Dict[str, str]) -> str:
    """`text` with the value of each key in `changes` replaced; every other byte kept."""
    entries = parse(text)
    for key in changes:
        entry = entries.get(key)
        if entry is None:
            raise RewriteRefused(key, "is not defined")
        if entry.duplicate:
            raise RewriteRefused(key, "is defined more than once")
        if entry.multiline:
            raise RewriteRefused(key, "has a multi-line value")
        if "${" in entry.raw:
            raise RewriteRefused(key, "holds a ${...} reference")
    spans = sorted((entries[key].start, entries[key].end, _format(new, entries[key].quote))
                   for key, new in changes.items())
    pieces = []
    pos = 0
    for start, end, replacement in spans:
        pieces.append(text[pos:start])
        pieces.append(replacement)
        pos = end
    pieces.append(text[pos:])
    return "".join(pieces)
