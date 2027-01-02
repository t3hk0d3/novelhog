"""The channel registry (spec 6.6)."""

from datetime import UTC, datetime
from typing import Any

import pytest
import requests

from novelhog import config, vapid
from novelhog.domain.types import Subscription
from novelhog.notifications import channels
from novelhog.notifications.channels import RegistryHolder, build_registry
from novelhog.notifications.rules import NotificationMessage
from novelhog.repo import Repo
from novelhog.settings_source import SettingsSource

SESSION = requests.Session()
ON = config.load(
    {"NOVELHOG_PUBLIC_URL": "https://n.example", "NOVELHOG_VAPID_SUBJECT": "mailto:me@example.com"}
)
SUBSCRIPTION = Subscription("SB1", "webpush", {}, "k", None, datetime(2026, 1, 1, tzinfo=UTC))
MESSAGE = NotificationMessage("Title", "Body", "https://n.example/", "icon.png", "topic")


class TestBuildRegistry:
    def test_build_registry__registers_webpush_when_configured_and_keys_exist(
        self, repo: Repo
    ) -> None:
        vapid.ensure_keys(repo)
        registry = build_registry(ON, repo, SESSION)
        assert list(registry) == ["webpush"]
        assert registry["webpush"].name == "webpush"

    def test_build_registry__registers_nothing_without_keys(self, repo: Repo) -> None:
        assert build_registry(ON, repo, SESSION) == {}

    def test_build_registry__registers_nothing_when_push_is_not_configured(
        self, repo: Repo
    ) -> None:
        vapid.ensure_keys(repo)
        assert build_registry(config.load({}), repo, SESSION) == {}


class TestRegistryHolder:
    def test_get__picks_up_keys_stored_after_the_holder_was_built(self, repo: Repo) -> None:
        holder = RegistryHolder(SettingsSource(ON), repo, SESSION)
        assert holder.get() == {}
        vapid.ensure_keys(repo)
        assert list(holder.get()) == ["webpush"]

    def test_get__keeps_the_registry_once_webpush_is_registered(self, repo: Repo) -> None:
        vapid.ensure_keys(repo)
        holder = RegistryHolder(SettingsSource(ON), repo, SESSION)
        assert holder.get() is holder.get()

    def test_get__stays_empty_when_push_is_not_configured(self, repo: Repo) -> None:
        vapid.ensure_keys(repo)
        assert RegistryHolder(SettingsSource(config.load({})), repo, SESSION).get() == {}


class TestRegistryHolder__WhenTheStoredContactChanges:
    @pytest.fixture
    def source(self, repo: Repo) -> SettingsSource:
        """Settings with only the public URL in the environment; the push keys exist."""
        vapid.ensure_keys(repo)
        environment = config.load({"NOVELHOG_PUBLIC_URL": "https://n.example"})
        return SettingsSource(environment, repo.settings)

    @staticmethod
    def _store(repo: Repo, source: SettingsSource, contact: str | None) -> None:
        repo.settings.update_overrides({"vapid_subject": contact})
        source.reload()

    def test_get__adds_webpush_once_a_contact_is_stored(
        self, repo: Repo, source: SettingsSource
    ) -> None:
        holder = RegistryHolder(source, repo, SESSION)
        assert holder.get() == {}
        self._store(repo, source, "mailto:a@example.com")
        assert list(holder.get()) == ["webpush"]

    def test_get__signs_with_the_new_contact(
        self, repo: Repo, source: SettingsSource, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        sent: list[Any] = []
        monkeypatch.setattr(channels, "webpush", lambda **kw: sent.append(kw["vapid_claims"]))
        self._store(repo, source, "mailto:a@example.com")
        holder = RegistryHolder(source, repo, SESSION)
        self._store(repo, source, "mailto:b@example.com")
        holder.get()["webpush"].send(SUBSCRIPTION, MESSAGE)
        assert sent == [{"sub": "mailto:b@example.com"}]

    def test_get__drops_webpush_once_the_contact_is_removed(
        self, repo: Repo, source: SettingsSource
    ) -> None:
        self._store(repo, source, "mailto:a@example.com")
        holder = RegistryHolder(source, repo, SESSION)
        self._store(repo, source, None)
        assert holder.get() == {}
