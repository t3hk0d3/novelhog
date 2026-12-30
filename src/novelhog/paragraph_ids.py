"""Paragraph ids: stable names for the places in a chapter that a link can point at.

The reader gives the same ids while it renders a chapter (`web/src/lib/paragraphIds.ts`); this is
the server's half, and `tests/fixtures/paragraph_ids.json` holds both to the same values. Saved
places and exported books refer to the ids, so how they are made must never change.

An id is `<chapter id>-<hash>`, the hash being the 32-bit FNV-1a of `<n>:<text>` in UTF-8 as 8 hex
digits; n counts the paragraphs of the chapter with that same text from 1. The text has an image
as its alt text, asterisks left out (Markdown parsers differ on which ones are emphasis) and its
white space collapsed.
"""

import re
from collections import Counter
from collections.abc import Sequence

from markdown_it.token import Token

# JavaScript's `\s`, which differs from Python's, and U+0085, which only Python counts.
_SPACE = re.compile(
    r"[\t\n\v\f\r \u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+",
)


def short_hash(text: str) -> str:
    """Return the 32-bit FNV-1a of the UTF-8 text as 8 hex digits."""
    value = 0x811C9DC5
    for byte in text.encode():
        value = (value ^ byte) * 0x01000193 & 0xFFFFFFFF
    return f"{value:08x}"


def _text(tokens: Sequence[Token]) -> str:
    """The text a reader sees, an image standing as its alt text and a line break as a space."""
    parts: list[str] = []
    for token in tokens:
        if token.type == "image":
            parts.append(_text(token.children or []))
        elif token.type in {"softbreak", "hardbreak"}:
            parts.append(" ")
        else:
            parts.append(token.content)
    return "".join(parts)


def set_paragraph_ids(chapter_id: str, tokens: Sequence[Token]) -> None:
    """Set the `id` attribute of each paragraph in a chapter's parsed Markdown.

    A paragraph of a tight list is not drawn, so its list item gets the id.
    """
    seen: Counter[str] = Counter()
    used: set[str] = set()
    for index, token in enumerate(tokens):
        if token.type != "paragraph_open":
            continue
        text = _SPACE.sub(" ", _text(tokens[index + 1].children or []).replace("*", "")).strip(" ")
        seen[text] += 1
        paragraph_id = f"{chapter_id}-{short_hash(f'{seen[text]}:{text}')}"
        if paragraph_id in used:  # two texts with one hash; a document may hold an id only once
            continue
        used.add(paragraph_id)
        (tokens[index - 1] if token.hidden else token).attrs["id"] = paragraph_id
