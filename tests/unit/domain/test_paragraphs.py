"""Unit tests for novelhog.domain.paragraphs."""

import time

from novelhog import ids
from novelhog.domain.paragraphs import carried_ids, first_ids, locate
from novelhog.html_to_markdown import convert

CHAPTER = "CH000000000001"
OTHER = "CH000000000002"


def _lines(markdown: str) -> list[int]:
    return [p.line for p in locate(CHAPTER, markdown, None)]


class TestLocate__OnConvertedMarkdown:
    def test_locate__finds_paragraphs_and_list_items_by_line(self) -> None:
        body = "<p>One<br>more</p><ul><li>a</li><li><p>b</p><p>c</p></li></ul><p>- not a list</p>"
        markdown = convert(body, lambda _: None).markdown
        starts = [markdown.split("\n")[line - 1].strip() for line in _lines(markdown)]
        assert starts == ["One\\", "- a", "- b", "c", "\\- not a list"]

    def test_locate__image_data_does_not_shift_the_lines(self) -> None:
        assert _lines("One\n\n![map](data:image/png;base64,AAAA)\n\n(data: a\n\nb)") == [1, 3, 5, 7]

    def test_locate__empty_text_has_no_paragraphs(self) -> None:
        assert locate(CHAPTER, "", None) == []


class TestLocate__WithoutStoredIds:
    def test_locate__derives_valid_distinct_ids(self) -> None:
        found = [p.id for p in locate(CHAPTER, "One\n\n\\*\n\nTwo\n\n\\*", None)]
        assert len(set(found)) == 4
        assert all(ids.is_valid(i, "PG") for i in found)

    def test_locate__derivation_never_changes(self) -> None:
        # Content stored before ids were kept relies on this exact value.
        assert [p.id for p in locate(CHAPTER, "One", None)] == ["PGaybgaa32r3kb"]

    def test_locate__same_text_in_another_chapter_has_another_id(self) -> None:
        assert locate(CHAPTER, "One", None) != locate(OTHER, "One", None)


class TestLocate__WithStoredIds:
    def test_locate__returns_them_in_order(self) -> None:
        found = locate(CHAPTER, "One\n\nTwo", ["PGa", "PGb"])
        assert [(p.id, p.line) for p in found] == [("PGa", 1), ("PGb", 3)]


class TestCarriedIds__OnANewDownload:
    OLD = "The gate was shut.\n\nHe knocked twice and waited.\n\nNobody came."

    def _carried(self, new: str) -> tuple[list[str], list[str]]:
        old_ids = first_ids(CHAPTER, self.OLD)
        return old_ids, carried_ids(CHAPTER, self.OLD, old_ids, new)

    def test_carried_ids__same_text_keeps_every_id(self) -> None:
        old, new = self._carried(self.OLD)
        assert new == old

    def test_carried_ids__edited_paragraph_keeps_its_id(self) -> None:
        old, new = self._carried(self.OLD.replace("knocked twice", "knocked *three* times"))
        assert new == old

    def test_carried_ids__edit_of_text_without_spaces_keeps_its_id(self) -> None:
        before = "他敲了两次门，然后等待。"
        old = first_ids(CHAPTER, before)
        assert carried_ids(CHAPTER, before, old, "他敲了三次门，然后等待。") == old

    def test_carried_ids__inserted_paragraph_gets_a_new_id(self) -> None:
        old, new = self._carried("Translator's note.\n\n" + self.OLD)
        assert new[1:] == old
        assert new[0] not in old

    def test_carried_ids__removed_paragraph_leaves_the_others(self) -> None:
        old, new = self._carried("The gate was shut.\n\nNobody came.")
        assert new == [old[0], old[2]]

    def test_carried_ids__rewritten_paragraph_gets_a_new_id(self) -> None:
        old, new = self._carried(self.OLD.replace("He knocked twice and waited.", "Rain fell."))
        assert (new[0], new[2]) == (old[0], old[2])
        assert new[1] not in old

    def test_carried_ids__text_that_returns_beside_its_edit_stays_distinct(self) -> None:
        first = "He knocked twice."
        old = first_ids(CHAPTER, first)
        edited = carried_ids(CHAPTER, first, old, "He knocked thrice.")
        both = carried_ids(CHAPTER, "He knocked thrice.", edited, f"He knocked thrice.\n\n{first}")
        assert both[0] == old[0]
        assert len(set(both)) == 2

    def test_carried_ids__content_without_stored_ids_carries_the_derived_ones(self) -> None:
        old = [p.id for p in locate(CHAPTER, self.OLD, None)]
        assert carried_ids(CHAPTER, self.OLD, None, f"New.\n\n{self.OLD}")[1:] == old

    def test_carried_ids__rewrite_of_a_huge_chapter_is_fast(self) -> None:
        old = "\n\n".join(f"old{n} " * 3 + "some common words here" for n in range(3000))
        new = "\n\n".join(f"new{n} " * 3 + "quite other text there" for n in range(3000))
        started = time.perf_counter()
        assert len(set(carried_ids(CHAPTER, old, None, new))) == 3000
        assert time.perf_counter() - started < 5
