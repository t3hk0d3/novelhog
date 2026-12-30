"""Unit tests for novelhog.paragraph_ids."""

import json
from pathlib import Path
from typing import Any

import pytest
from markdown_it import MarkdownIt

from novelhog import paragraph_ids
from novelhog.paragraph_ids import set_paragraph_ids, short_hash

# Shared with web/src/lib/paragraphIds.test.ts: the reader must give the same ids.
SHARED = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "paragraph_ids.json").read_text(encoding="utf-8")
)


def _ids(chapter_id: str, markdown: str) -> list[object]:
    tokens = MarkdownIt("commonmark", {"html": False}).parse(markdown)
    set_paragraph_ids(chapter_id, tokens)
    return [token.attrs["id"] for token in tokens if "id" in token.attrs]


class TestShortHash:
    @pytest.mark.parametrize("case", SHARED["hashes"], ids=lambda case: repr(case["text"]))
    def test_short_hash__matches_the_shared_fixture(self, case: dict[str, str]) -> None:
        assert short_hash(case["text"]) == case["hash"]


class TestSetParagraphIds:
    @pytest.mark.parametrize("case", SHARED["chapters"], ids=lambda case: case["name"])
    def test_set_paragraph_ids__matches_the_shared_fixture(self, case: dict[str, Any]) -> None:
        assert _ids(case["chapter_id"], case["markdown"]) == case["ids"]

    def test_set_paragraph_ids__never_gives_an_id_twice(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(paragraph_ids, "short_hash", lambda _: "00000000")
        assert _ids("CH000000000001", "One\n\nTwo") == ["CH000000000001-00000000"]
