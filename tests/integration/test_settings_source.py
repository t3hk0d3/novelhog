"""The source of the effective settings: environment, then database, then defaults."""

from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError

from novelhog import config
from novelhog.domain.app_settings import Source
from novelhog.domain.refresh import RefreshBounds
from novelhog.repo import Repo
from novelhog.settings_source import SettingsSource

DAY = 86400


@pytest.fixture
def queries(repo: Repo) -> Iterator[list[str]]:
    """Every statement the repo's engine runs during the test."""
    seen: list[str] = []

    def record(_conn: Any, _cursor: Any, statement: str, *_rest: Any) -> None:
        seen.append(statement)

    event.listen(repo.engine, "before_cursor_execute", record)
    yield seen
    event.remove(repo.engine, "before_cursor_execute", record)


class TestCurrent__BeforeTheFirstReload:
    def test_current__returns_the_environment_settings_without_a_query(
        self, repo: Repo, queries: list[str]
    ) -> None:
        environment = config.load({"NOVELHOG_MAX_TOC_PAGES": "5"})
        source = SettingsSource(environment, repo.settings)
        assert source.current() == environment
        assert source.environment is environment
        assert queries == []


class TestReload__AfterAStoredValueChanged:
    def test_reload__returns_the_new_value_and_current_does_too(self, repo: Repo) -> None:
        source = SettingsSource(config.load({}), repo.settings)
        source.reload()
        repo.settings.update_overrides({"max_toc_pages": 7})
        assert source.reload().max_toc_pages == 7
        assert source.current().max_toc_pages == 7
        assert source.resolved().sources["max_toc_pages"] is Source.DATABASE

    def test_reload__leaves_settings_that_are_not_editable_alone(self, repo: Repo) -> None:
        source = SettingsSource(config.load({}), repo.settings)
        repo.settings.update_overrides({"allowed_hosts": ["evil.test"], "claim_ttl": 1})
        assert source.reload() == source.environment
        assert set(source.resolved().ignored) == {"allowed_hosts", "claim_ttl"}


class TestReload__AfterTheStoredValueWasReset:
    def test_reload__returns_the_default_again(self, repo: Repo) -> None:
        source = SettingsSource(config.load({}), repo.settings)
        repo.settings.update_overrides({"max_toc_pages": 7})
        source.reload()
        repo.settings.update_overrides({"max_toc_pages": None})
        assert source.reload().max_toc_pages == 1000


class TestReload__WithAValueSetByTheEnvironment:
    def test_reload__keeps_it(self, repo: Repo) -> None:
        source = SettingsSource(config.load({"NOVELHOG_MAX_TOC_PAGES": "5"}), repo.settings)
        repo.settings.update_overrides({"max_toc_pages": 7})
        assert source.reload().max_toc_pages == 5
        assert source.resolved().sources["max_toc_pages"] is Source.ENV


class TestReload__WhenTheDatabaseReadFails:
    def test_reload__raises_and_current_keeps_the_previous_snapshot(
        self, empty_database_url: str
    ) -> None:
        own = Repo(empty_database_url)
        try:
            own.migrate()
            own.settings.update_overrides({"max_toc_pages": 7})
            source = SettingsSource(config.load({}), own.settings)
            source.reload()
            with own.engine.begin() as conn:
                conn.execute(text("DROP TABLE settings"))
            with pytest.raises(DBAPIError):
                source.reload()
            assert source.current().max_toc_pages == 7
        finally:
            own.engine.dispose()


class TestReload__WithoutAStore:
    def test_reload__returns_the_environment_settings(self) -> None:
        environment = config.load({})
        assert SettingsSource(environment).reload() == environment


class TestRefreshBounds__AfterAReload:
    def test_refresh_bounds__returns_the_current_bounds(self, repo: Repo) -> None:
        source = SettingsSource(config.load({}), repo.settings)
        assert source.refresh_bounds() == RefreshBounds(21600, 30 * DAY)
        repo.settings.update_overrides({"refresh_min_interval": DAY})
        source.reload()
        assert source.refresh_bounds() == RefreshBounds(DAY, 30 * DAY)
