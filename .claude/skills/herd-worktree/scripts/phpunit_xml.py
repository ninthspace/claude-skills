"""`phpunit.xml` `<env>` and `<server>` values, read and rewritten by pattern (FR5).

The file is never parsed as XML and re-serialised: a rewrite replaces only
the text inside one `value` attribute, so every other byte stays as it was.
"""

import html
import re
from dataclasses import dataclass
from typing import Dict, List

_TAG = re.compile(r"<(env|server)\b([^<>]*?)/?>", re.IGNORECASE)
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_ATTRIBUTE = re.compile(r"""([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*("([^"]*)"|'([^']*)')""")


@dataclass
class Tag:
    name: str
    value: str
    quote: str  # the value attribute's quote character
    start: int  # span of the value attribute's contents in the text
    end: int
    duplicate: bool = False
    multiline: bool = False


def tags(text: str) -> List[Tag]:
    """Every `<env>` and `<server>` tag with both `name` and `value`, in order."""
    found = []
    comments = [(c.start(), c.end()) for c in _COMMENT.finditer(text)]
    for tag in _TAG.finditer(text):
        if any(start <= tag.start() < end for start, end in comments):
            continue  # a commented-out tag sets nothing
        attrs = {}
        offset = tag.start(2)
        for attr in _ATTRIBUTE.finditer(tag.group(2)):
            quote = attr.group(2)[0]
            group = 3 if quote == '"' else 4
            attrs[attr.group(1).lower()] = (
                attr.group(group),
                quote,
                offset + attr.start(group),
                offset + attr.end(group),
            )
        if "name" in attrs and "value" in attrs:
            raw, quote, start, end = attrs["value"]
            found.append(
                Tag(
                    name=html.unescape(attrs["name"][0]),
                    value=html.unescape(raw),
                    quote=quote,
                    start=start,
                    end=end,
                    multiline="\n" in raw or "\r" in raw,
                )
            )
    return found


def parse(text: str) -> Dict[str, Tag]:
    """Each name an `<env>` or `<server>` tag sets; a name set twice is marked."""
    result: Dict[str, Tag] = {}
    for tag in tags(text):
        if tag.name in result:
            result[tag.name].duplicate = True
            continue
        result[tag.name] = tag
    return result


def _escape(value: str, quote: str) -> str:
    escaped = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return escaped.replace(quote, "&quot;" if quote == '"' else "&apos;")


def rewrite(text: str, changes: Dict[str, str]) -> str:
    """`text` with the `value` of each named `<env>`/`<server>` tag replaced."""
    spans = sorted(
        (tag.start, tag.end, _escape(changes[tag.name], tag.quote))
        for tag in tags(text)
        if tag.name in changes
    )
    pieces = []
    pos = 0
    for start, end, replacement in spans:
        pieces.append(text[pos:start])
        pieces.append(replacement)
        pos = end
    pieces.append(text[pos:])
    return "".join(pieces)
