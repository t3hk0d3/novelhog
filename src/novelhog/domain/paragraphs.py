"""Paragraph ids: stable names for the places in a chapter that a reader can point at.

A paragraph is one block of a chapter's Markdown: a paragraph, or one item of a list. Its id is
first derived from the chapter and the text, so content stored without ids has them too. When a
chapter is downloaded again its paragraphs keep their ids, edited ones included; only a paragraph
that is new or was rewritten gets another one. An id is unique across chapters.

The split relies on the form `html_to_markdown` writes: blocks are separated by blank lines, and
a line that starts like a list item is one, since the converter escapes text that only looks so.

Both the split and the derivation are frozen: content stored without ids depends on them.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from novelhog import ids

_LIST_ITEM = re.compile(r" *(?:-|\d{1,9}\.) ")
_IMAGE_DATA = re.compile(r"\(data:image/[^)\s]*\)")
_CJK = "\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af"
# A word, or one character of a script written without spaces.
_WORD = re.compile(rf"[{_CJK}]|[^\W{_CJK}]+")
# An edited paragraph shares at least this much of its words with the earlier one.
_SAME = 0.5
# How many earlier paragraphs an edited one is compared with; bounds the work on a rewrite.
_WINDOW = 20


@dataclass(frozen=True)
class Paragraph:
    """A paragraph's id and the 1-based line of the chapter's Markdown it starts on."""

    id: str
    line: int


def _split(markdown: str) -> list[tuple[int, str]]:
    """Return each paragraph's first line number and text, image data left out."""
    found: list[tuple[int, list[str]]] = []
    after_blank = True
    for number, line in enumerate(_IMAGE_DATA.sub("()", markdown).split("\n"), start=1):
        if not line.strip():
            after_blank = True
            continue
        if after_blank or _LIST_ITEM.match(line):
            found.append((number, []))
        found[-1][1].append(line.strip())
        after_blank = False
    return [(number, "\n".join(lines)) for number, lines in found]


def _fill(chapter_id: str, texts: Sequence[str], known: Sequence[str | None]) -> list[str]:
    """Give every paragraph without a known id a derived one, numbering repeated texts."""
    used = {paragraph_id for paragraph_id in known if paragraph_id is not None}
    repeats: dict[str, int] = {}
    filled: list[str] = []
    for text, paragraph_id in zip(texts, known, strict=True):
        new = paragraph_id
        while new is None:
            repeat = repeats.get(text, 0)
            repeats[text] = repeat + 1
            candidate = ids.derived_id("PG", chapter_id, str(repeat), text)
            if candidate not in used:
                new = candidate
                used.add(new)
        filled.append(new)
    return filled


def _resolve(chapter_id: str, texts: Sequence[str], stored: Sequence[str] | None) -> list[str]:
    if stored is not None and len(stored) == len(texts):
        return list(stored)
    return _fill(chapter_id, texts, [None] * len(texts))


def locate(chapter_id: str, markdown: str, stored: Sequence[str] | None) -> list[Paragraph]:
    """Return the paragraphs of a chapter's stored Markdown in order.

    `stored` are the ids kept with it, None for content stored before ids were kept.
    """
    blocks = _split(markdown)
    found = _resolve(chapter_id, [text for _, text in blocks], stored)
    return [Paragraph(i, line) for i, (line, _) in zip(found, blocks, strict=True)]


def first_ids(chapter_id: str, markdown: str) -> list[str]:
    """Return the ids of a chapter stored for the first time, in paragraph order."""
    return _resolve(chapter_id, [text for _, text in _split(markdown)], None)


def carried_ids(
    chapter_id: str, old_markdown: str, old_stored: Sequence[str] | None, markdown: str
) -> list[str]:
    """Return the ids for `markdown`, which replaces `old_markdown`, in paragraph order.

    Unchanged and edited paragraphs keep the ids they had.
    """
    old = [text for _, text in _split(old_markdown)]
    new = [text for _, text in _split(markdown)]
    old_ids = _resolve(chapter_id, old, old_stored)
    known: list[str | None] = [None] * len(new)
    matcher = SequenceMatcher(None, old, new, autojunk=False)
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if tag == "equal":
            known[new_start:new_end] = old_ids[old_start:old_end]
        elif tag == "replace":
            pairs = _pair_edited(old[old_start:old_end], new[new_start:new_end])
            for old_index, new_index in pairs:
                known[new_start + new_index] = old_ids[old_start + old_index]
    return _fill(chapter_id, new, known)


def _pair_edited(old: Sequence[str], new: Sequence[str]) -> list[tuple[int, int]]:
    """Pair each new paragraph with the most similar earlier one, keeping their order."""
    old_words = [frozenset(_WORD.findall(text)) for text in old]
    pairs: list[tuple[int, int]] = []
    start = 0
    for new_index, text in enumerate(new):
        words = frozenset(_WORD.findall(text))
        best, best_score = -1, 0.0
        for old_index in range(start, min(start + _WINDOW, len(old))):
            score = _similarity(old_words[old_index], words)
            if score > best_score:
                best, best_score = old_index, score
        if best_score >= _SAME:
            pairs.append((best, new_index))
            start = best + 1
    return pairs


def _similarity(one: frozenset[str], other: frozenset[str]) -> float:
    """How much two sets of words overlap, 0..1."""
    total = len(one) + len(other)
    return 2 * len(one & other) / total if total else 0.0
