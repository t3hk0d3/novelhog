"""Tests for GET and PATCH /api/v1/config (settings spec section 6)."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from novelhog import vapid
from novelhog.repo import Repo

CONFIG = "/api/v1/config"
DAY = 86400
SHOWN = [
    "refresh_min_interval",
    "refresh_max_interval",
    "request_delay",
    "max_toc_pages",
    "max_image_bytes",
    "max_image_pixels",
    "image_max_dimension",
    "vapid_subject",
    "public_url",
    "allowed_hosts",
    "allow_private_fetch",
]
HIDDEN = [
    "data_dir",
    "database_url",
    "flaresolverr_url",
    "scraper_dir",
    "static_backend",
    "static_base_url",
    "claim_ttl",
    "idle_sleep",
    "worker_id",
    "http_port",
]


def items(response: Any) -> dict[str, dict[str, Any]]:
    """The settings of a successful response by key."""
    assert response.status_code == 200, response.text
    return {item["key"]: item for item in response.json()["items"]}


def patch(client: TestClient, **values: object) -> Any:
    return client.patch(CONFIG, json={"values": values})


def refused(response: Any) -> tuple[int, str, str]:
    """The status, code and `details.key` of an error response."""
    error = response.json()["error"]
    return response.status_code, error["code"], error["details"]["key"]


@pytest.fixture
def locked(make_client: Callable[..., TestClient]) -> TestClient:
    """A client whose environment sets `max_toc_pages`."""
    return make_client(max_toc_pages=5, env_keys=frozenset({"max_toc_pages"}))


class TestGetConfig__WithOneSettingFromEachSource:
    @pytest.fixture
    def response(self, locked: TestClient, repo: Repo) -> Any:
        repo.settings.update_overrides({"request_delay": 2.5})
        return locked.get(CONFIG)

    def test_get_config__returns_the_shown_settings_in_spec_order(self, response: Any) -> None:
        assert [item["key"] for item in response.json()["items"]] == SHOWN

    def test_get_config__reports_value_default_and_source(self, response: Any) -> None:
        shown = items(response)
        reported = {
            key: (shown[key]["value"], shown[key]["default"], shown[key]["source"])
            for key in ("max_toc_pages", "request_delay", "max_image_bytes")
        }
        assert reported == {
            "max_toc_pages": (5, 1000, "env"),
            "request_delay": (2.5, 1.0, "database"),
            "max_image_bytes": (2097152, 2097152, "default"),
        }

    def test_get_config__reports_the_settings_that_cannot_be_edited(self, response: Any) -> None:
        shown = items(response)
        assert [key for key in SHOWN if not shown[key]["editable"]] == SHOWN[-2:]
        assert shown["allowed_hosts"]["value"] == ["extra.test"]
        assert shown["allowed_hosts"]["default"] == []
        assert shown["allow_private_fetch"]["value"] is False

    def test_get_config__reports_min_and_max_for_numbers_only(self, response: Any) -> None:
        shown = items(response)
        assert (shown["request_delay"]["min"], shown["request_delay"]["max"]) == (0, 3600)
        ranged = [key for key in SHOWN if shown[key]["min"] is not None]
        assert ranged == [key for key in SHOWN if shown[key]["max"] is not None] == SHOWN[:7]

    def test_get_config__names_the_full_variable(self, response: Any) -> None:
        shown = items(response)
        assert shown["max_toc_pages"]["variable"] == "NOVELHOG_MAX_TOC_PAGES"
        assert shown["vapid_subject"]["variable"] == "NOVELHOG_VAPID_SUBJECT"

    def test_get_config__contains_no_hidden_setting(
        self, response: Any, migrated_database: str
    ) -> None:
        assert not set(items(response)) & set(HIDDEN)
        assert migrated_database not in response.text


class TestPatchConfig__WithValidValues:
    def test_patch_config__stores_and_returns_them(self, client: TestClient, repo: Repo) -> None:
        shown = items(patch(client, request_delay=2, image_max_dimension=0))
        assert (shown["request_delay"]["value"], shown["request_delay"]["source"]) == (
            2, "database",
        )  # fmt: skip
        assert repo.settings.overrides() == {"request_delay": 2.0, "image_max_dimension": 0}

    def test_patch_config__the_next_get_returns_them(self, client: TestClient) -> None:
        changed = patch(client, max_toc_pages=7)
        assert client.get(CONFIG).json() == changed.json()
        assert items(changed)["max_toc_pages"]["value"] == 7


class TestPatchConfig__WithNull:
    def test_patch_config__returns_to_the_default(self, client: TestClient, repo: Repo) -> None:
        patch(client, max_toc_pages=7)
        item = items(patch(client, max_toc_pages=None))["max_toc_pages"]
        assert (item["value"], item["source"]) == (1000, "default")
        assert repo.settings.overrides() == {}


class TestPatchConfig__WithAnInvalidValue:
    def test_patch_config__names_the_key_and_stores_nothing(
        self, client: TestClient, repo: Repo
    ) -> None:
        response = patch(client, request_delay=2, max_toc_pages=0)
        assert refused(response) == (422, "invalid_setting", "max_toc_pages")
        assert repo.settings.overrides() == {}

    @pytest.mark.parametrize("number", ["NaN", "1e400", "-Infinity"])
    @pytest.mark.parametrize("key", ["request_delay", "max_toc_pages"])
    def test_patch_config__refuses_numbers_json_cannot_hold(
        self, client: TestClient, repo: Repo, key: str, number: str
    ) -> None:
        response = client.patch(
            CONFIG,
            content=f'{{"values": {{"{key}": {number}}}}}',
            headers={"Content-Type": "application/json"},
        )
        assert refused(response) == (422, "invalid_setting", key)
        assert repo.settings.overrides() == {}


class TestPatchConfig__WithAContactThatCannotBeStoredOrSent:
    @pytest.mark.parametrize("escape", ["\\ud800", "\\u0000"])
    def test_patch_config__refuses_it_and_the_page_still_loads(
        self, client: TestClient, repo: Repo, escape: str
    ) -> None:
        response = client.patch(
            CONFIG,
            content=f'{{"values": {{"vapid_subject": "mailto:{escape}@example.com"}}}}',
            headers={"Content-Type": "application/json"},
        )
        assert refused(response) == (422, "invalid_setting", "vapid_subject")
        assert repo.settings.overrides() == {}
        assert client.get(CONFIG).status_code == 200


class TestPatchConfig__WithAKeySetByTheEnvironment:
    @pytest.mark.parametrize("value", [7, None, "not even valid"])
    def test_patch_config__returns_409_and_stores_nothing(
        self, locked: TestClient, repo: Repo, value: object
    ) -> None:
        response = patch(locked, request_delay=2, max_toc_pages=value)
        assert refused(response) == (409, "setting_locked", "max_toc_pages")
        details = response.json()["error"]["details"]
        assert details["variable"] == "NOVELHOG_MAX_TOC_PAGES"
        assert repo.settings.overrides() == {}


class TestPatchConfig__WithAKeyThatIsNotEditable:
    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("allowed_hosts", ["evil.test"]),
            ("allow_private_fetch", True),
            ("database_url", "sqlite://"),
            ("nonsense", None),
        ],
    )
    def test_patch_config__returns_422_and_stores_nothing(
        self, locked: TestClient, repo: Repo, key: str, value: object
    ) -> None:
        # Reported before the locked key that comes first in the request.
        response = patch(locked, max_toc_pages=7, **{key: value})
        assert refused(response) == (422, "setting_not_editable", key)
        assert repo.settings.overrides() == {}


class TestPatchConfig__WithConflictingBounds:
    def test_patch_config__refuses_a_minimum_above_the_maximum(
        self, client: TestClient, repo: Repo
    ) -> None:
        response = patch(client, refresh_min_interval=31 * DAY)
        assert refused(response) == (422, "invalid_setting", "refresh_min_interval")
        assert repo.settings.overrides() == {}

    def test_patch_config__refuses_a_reset_that_leaves_the_minimum_above_the_default(
        self, client: TestClient, repo: Repo
    ) -> None:
        stored = {"refresh_min_interval": 60 * DAY, "refresh_max_interval": 90 * DAY}
        assert patch(client, **stored).status_code == 200
        response = patch(client, refresh_max_interval=None)
        assert refused(response) == (422, "invalid_setting", "refresh_max_interval")
        assert repo.settings.overrides() == stored

    def test_patch_config__saves_a_change_to_another_key(
        self, client: TestClient, repo: Repo
    ) -> None:
        repo.settings.update_overrides({"refresh_min_interval": 60 * DAY})
        assert items(patch(client, max_toc_pages=7))["max_toc_pages"]["value"] == 7


class TestPatchConfig__WithAMalformedBody:
    @pytest.mark.parametrize("body", [{"values": {}}, {}, {"values": [1]}, {"values": {}, "x": 1}])
    def test_patch_config__returns_validation_error(
        self, client: TestClient, body: dict[str, object]
    ) -> None:
        response = client.patch(CONFIG, json=body)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"


class TestPatchConfig__WithAContactThatEnablesPush:
    def test_patch_config__creates_the_keys_and_settings_report_push(
        self, make_client: Callable[..., TestClient], repo: Repo
    ) -> None:
        client = make_client(vapid_subject=None)
        assert vapid.load(repo) is None
        assert patch(client, vapid_subject="mailto:me@example.com").status_code == 200
        keys = vapid.load(repo)
        assert keys is not None
        webpush = client.get("/api/v1/settings").json()["notifications"]["channels"]["webpush"]
        assert webpush == {"enabled": True, "vapid_public_key": keys.public_key}


class TestPatchConfig__WithAPublicUrl:
    URL = "https://saved.test"

    @pytest.fixture
    def saved(self, make_client: Callable[..., TestClient]) -> TestClient:
        """A client without a public URL in its environment, after saving one."""
        client = make_client(public_url=None)
        assert items(patch(client, public_url=self.URL))["public_url"]["value"] == self.URL
        return client

    def test_patch_config__enables_push_when_a_contact_is_set(
        self, saved: TestClient, repo: Repo
    ) -> None:
        assert vapid.load(repo) is not None
        channels = saved.get("/api/v1/settings").json()["notifications"]["channels"]
        assert channels["webpush"]["enabled"] is True

    def test_patch_config__does_not_let_its_host_through(self, saved: TestClient) -> None:
        response = saved.get(CONFIG, headers={"Host": "saved.test"})
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "host_not_allowed"

    def test_patch_config__does_not_let_its_host_through_after_a_restart(
        self, saved: TestClient, make_client: Callable[..., TestClient]
    ) -> None:
        restarted = make_client(public_url=None)
        assert items(restarted.get(CONFIG))["public_url"]["value"] == self.URL
        assert restarted.get(CONFIG, headers={"Host": "saved.test"}).status_code == 403


class TestPatchConfig__FromAnotherOrigin:
    def test_patch_config__returns_403_and_stores_nothing(
        self, client: TestClient, repo: Repo
    ) -> None:
        response = client.patch(
            CONFIG, json={"values": {"max_toc_pages": 7}}, headers={"Origin": "https://evil.test"}
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "cross_origin"
        assert repo.settings.overrides() == {}
