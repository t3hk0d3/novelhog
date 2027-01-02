"""Tests for the rules of settings that can be stored in the database."""

from typing import Any

import py_vapid
import pytest

from novelhog.domain.app_settings import (
    SHOWN,
    Source,
    check_bounds,
    resolve,
    validate,
)
from novelhog.domain.errors import ValidationFailed

DAY = 86400

BASE: dict[str, object] = {
    "refresh_min_interval": 21600,
    "refresh_max_interval": 30 * DAY,
    "request_delay": 1.0,
    "max_toc_pages": 1000,
    "max_image_bytes": 2097152,
    "max_image_pixels": 40000000,
    "image_max_dimension": 1600,
    "vapid_subject": None,
    "public_url": None,
    "allowed_hosts": (),
    "allow_private_fetch": False,
}
RANGES = [
    ("refresh_min_interval", 900, 31536000),
    ("refresh_max_interval", 900, 31536000),
    ("request_delay", 0, 3600),
    ("max_toc_pages", 1, 100000),
    ("max_image_bytes", 1024, 52428800),
    ("max_image_pixels", 10000, 200000000),
    ("image_max_dimension", 0, 20000),
]
WHOLE = [key for key, _, _ in RANGES if key != "request_delay"]
NONE: frozenset[str] = frozenset()


def refused(key: str, value: object) -> ValidationFailed:
    """The error `validate` raises for `value`."""
    with pytest.raises(ValidationFailed) as caught:
        validate(key, value)
    return caught.value


class TestShown:
    def test_shown__lists_the_settings_in_spec_order(self) -> None:
        assert [spec.key for spec in SHOWN] == list(BASE)

    def test_shown__only_the_access_settings_are_read_only(self) -> None:
        read_only = [spec.key for spec in SHOWN if not spec.editable]
        assert read_only == ["allowed_hosts", "allow_private_fetch"]


class TestValidate__WithAValueInsideTheRange:
    @pytest.mark.parametrize(
        ("key", "value"),
        [(key, value) for key, low, high in RANGES for value in (low, high, (low + high) // 2)]
        + [("vapid_subject", "mailto:me@example.com")],
    )
    def test_validate__returns_it(self, key: str, value: object) -> None:
        assert validate(key, value) == value

    def test_validate__returns_a_float_for_a_whole_request_delay(self) -> None:
        assert isinstance(validate("request_delay", 2), float)


class TestValidate__WithAValueOutsideTheRange:
    @pytest.mark.parametrize(
        ("key", "value"),
        [(key, value) for key, low, high in RANGES for value in (low - 1, high + 1)]
        + [("image_max_dimension", 1), ("image_max_dimension", 99)],
    )
    def test_validate__raises_invalid_setting_with_the_key(self, key: str, value: object) -> None:
        error = refused(key, value)
        assert (error.code, error.details) == ("invalid_setting", {"key": key})


class TestValidate__WithAWrongType:
    @pytest.mark.parametrize("key", [key for key, _, _ in RANGES])
    @pytest.mark.parametrize("value", [True, "1200", [1200], {}])
    def test_validate__raises_invalid_setting_with_the_key(self, key: str, value: object) -> None:
        error = refused(key, value)
        assert (error.code, error.details) == ("invalid_setting", {"key": key})

    @pytest.mark.parametrize("key", WHOLE)
    def test_validate__rejects_a_fraction_for_a_whole_number(self, key: str) -> None:
        assert refused(key, 1200.5).code == "invalid_setting"

    def test_validate__rejects_a_number_for_the_contact(self) -> None:
        assert refused("vapid_subject", 5).code == "invalid_setting"


class TestValidate__WithANumberThatIsNotFinite:
    @pytest.mark.parametrize("key", [key for key, _, _ in RANGES])
    @pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), 10**400])
    def test_validate__raises_invalid_setting(self, key: str, value: object) -> None:
        assert refused(key, value).code == "invalid_setting"


CONTACTS = ["mailto:me@example.com", "mailto:first.last+tag@mail.example.co.uk"]
CONTACTS += ["https://example.com", "https://push.example-site.org"]
BAD_CONTACTS = [
    "mailto:\ud800@example.com",  # half a surrogate pair: no response could carry it
    "mailto:\x00me@example.com",  # PostgreSQL cannot store it
    "mailto:m\u00e9@example.com",
    "https://example.com:8443",
    "https://example.com/contact",
    "https://example.com/",
    "http://example.com",
    "mailto:me@host",
    "mailto:@example.com",
    "mailto:me@example.com extra",
    "mailto:me@example.com\n",
    "me@example.com",
    "anything",
    "",
    "mailto:" + "a" * 182 + "@example.com",
]


class TestValidate__WithAVapidSubject:
    @pytest.mark.parametrize("value", CONTACTS)
    def test_validate__accepts_an_address_or_a_bare_https_site(self, value: str) -> None:
        assert validate("vapid_subject", value) == value

    @pytest.mark.parametrize("value", BAD_CONTACTS)
    def test_validate__rejects_anything_else(self, value: str) -> None:
        assert refused("vapid_subject", value).details == {"key": "vapid_subject"}

    def test_validate__accepts_up_to_200_characters(self) -> None:
        value = "mailto:" + "a" * 181 + "@example.com"
        assert len(value) == 200
        assert validate("vapid_subject", value) == value

    @pytest.mark.parametrize("value", CONTACTS)
    def test_validate__accepts_nothing_py_vapid_refuses(self, value: str) -> None:
        assert py_vapid._check_sub(value)  # noqa: SLF001 - the check that decides at send time


class TestValidate__WithAPublicUrl:
    @pytest.mark.parametrize(
        "value",
        [
            "https://novels.example.com",
            "https://novels.example.com/",
            "https://Homeserver:8443",
            "https://192.168.1.5",
        ],
    )
    def test_validate__accepts_an_https_origin(self, value: str) -> None:
        assert validate("public_url", value) == value

    @pytest.mark.parametrize(
        "value",
        [
            "http://novels.example.com",
            "novels.example.com",
            "https://",
            "https://user:secret@novels.example.com",
            "https://novels.example.com/books",
            "https://novels.example.com?x=1",
            "https://novels.example.com:port",
            "https://novels.example.com ",
            "https://novels.example.com\n",
            "https://n\ud800.example.com",
            "https://" + "a" * 193,
            "",
            5,
            ["https://novels.example.com"],
        ],
    )
    def test_validate__rejects_anything_else(self, value: object) -> None:
        error = refused("public_url", value)
        assert (error.code, error.details) == ("invalid_setting", {"key": "public_url"})


class TestValidate__WithAKeyThatIsNotEditable:
    @pytest.mark.parametrize("key", ["allowed_hosts", "database_url", "nonsense", ""])
    def test_validate__raises_setting_not_editable_with_the_key(self, key: str) -> None:
        error = refused(key, 1)
        assert (error.code, error.details) == ("setting_not_editable", {"key": key})


def base(**values: object) -> dict[str, object]:
    return BASE | values


class TestResolve__WithAKeySetByTheEnvironmentAndStored:
    def test_resolve__returns_the_environment_value(self) -> None:
        result = resolve(base(max_toc_pages=5), frozenset({"max_toc_pages"}), {"max_toc_pages": 7})
        assert result.values["max_toc_pages"] == 5
        assert result.sources["max_toc_pages"] is Source.ENV


class TestResolve__WithAKeyOnlyStored:
    def test_resolve__returns_it_with_source_database(self) -> None:
        result = resolve(BASE, NONE, {"max_toc_pages": 7})
        assert result.values["max_toc_pages"] == 7
        assert result.sources["max_toc_pages"] is Source.DATABASE


class TestResolve__WithNeither:
    def test_resolve__returns_the_base_values_with_source_default(self) -> None:
        result = resolve(BASE, NONE, {})
        assert result.values == {s.key: BASE[s.key] for s in SHOWN if s.editable}
        assert result.sources == {s.key: Source.DEFAULT for s in SHOWN}
        assert result.ignored == ()

    def test_resolve__reports_a_read_only_setting_from_the_environment(self) -> None:
        result = resolve(base(public_url="https://a.b"), frozenset({"public_url"}), {})
        assert result.sources["public_url"] is Source.ENV


class TestResolve__WithAnInvalidStoredValue:
    @pytest.mark.parametrize("value", [0, None, "7", float("nan")])
    def test_resolve__uses_the_base_value_and_lists_the_key(self, value: Any) -> None:
        result = resolve(BASE, NONE, {"max_toc_pages": value})
        assert result.values["max_toc_pages"] == 1000
        assert result.sources["max_toc_pages"] is Source.DEFAULT
        assert result.ignored == ("max_toc_pages",)


class TestResolve__WithAStoredKeyThisVersionDoesNotKnow:
    @pytest.mark.parametrize("key", ["from_the_future", "allowed_hosts"])
    def test_resolve__ignores_it_and_resolves_the_rest(self, key: str) -> None:
        result = resolve(BASE, NONE, {key: 1, "max_toc_pages": 7})
        assert result.ignored == (key,)
        assert result.values["max_toc_pages"] == 7
        assert result.sources.get(key, Source.DEFAULT) is Source.DEFAULT


class TestResolve__WithConflictingBounds:
    def test_resolve__lowers_a_stored_minimum_to_an_environment_maximum(self) -> None:
        result = resolve(
            base(refresh_max_interval=DAY),
            frozenset({"refresh_max_interval"}),
            {"refresh_min_interval": 2 * DAY},
        )
        assert result.values["refresh_min_interval"] == DAY
        assert result.values["refresh_max_interval"] == DAY

    def test_resolve__raises_a_stored_maximum_to_an_environment_minimum(self) -> None:
        result = resolve(
            base(refresh_min_interval=3 * DAY),
            frozenset({"refresh_min_interval"}),
            {"refresh_max_interval": DAY},
        )
        assert result.values["refresh_min_interval"] == 3 * DAY
        assert result.values["refresh_max_interval"] == 3 * DAY

    def test_resolve__lowers_the_minimum_when_both_are_stored(self) -> None:
        stored = {"refresh_min_interval": 2 * DAY, "refresh_max_interval": DAY}
        result = resolve(BASE, NONE, stored)
        assert result.values["refresh_min_interval"] == DAY
        assert result.values["refresh_max_interval"] == DAY

    def test_resolve__leaves_both_unchanged_when_neither_is_stored(self) -> None:
        conflicting = base(refresh_min_interval=2 * DAY, refresh_max_interval=DAY)
        result = resolve(conflicting, frozenset({"refresh_min_interval"}), {})
        assert result.values["refresh_min_interval"] == 2 * DAY
        assert result.values["refresh_max_interval"] == DAY


class TestCheckBounds__WithAChangeThatCrossesThem:
    @pytest.mark.parametrize(
        ("stored", "changed", "named"),
        [
            ({"refresh_min_interval": 31 * DAY}, ["refresh_min_interval"], "refresh_min_interval"),
            ({"refresh_max_interval": 900}, ["refresh_max_interval"], "refresh_max_interval"),
            (
                {"refresh_min_interval": 2 * DAY, "refresh_max_interval": DAY},
                ["refresh_max_interval", "refresh_min_interval"],
                "refresh_min_interval",
            ),
        ],
    )
    def test_check_bounds__raises_naming_the_changed_key(
        self, stored: dict[str, object], changed: list[str], named: str
    ) -> None:
        with pytest.raises(ValidationFailed) as caught:
            check_bounds(BASE, NONE, stored, changed)
        assert caught.value.code == "invalid_setting"
        assert caught.value.details == {"key": named}


class TestCheckBounds__WithAMaximumResetUnderAStoredMinimum:
    def test_check_bounds__raises_naming_the_maximum(self) -> None:
        with pytest.raises(ValidationFailed) as caught:
            check_bounds(BASE, NONE, {"refresh_min_interval": 60 * DAY}, ["refresh_max_interval"])
        assert caught.value.details == {"key": "refresh_max_interval"}


class TestCheckBounds__WithEqualBounds:
    def test_check_bounds__passes(self) -> None:
        stored = {"refresh_min_interval": DAY, "refresh_max_interval": DAY}
        check_bounds(BASE, NONE, stored, list(stored))


class TestCheckBounds__WithAConflictAndNeitherChanged:
    def test_check_bounds__passes(self) -> None:
        check_bounds(BASE, NONE, {"refresh_min_interval": 60 * DAY}, ["request_delay"])
