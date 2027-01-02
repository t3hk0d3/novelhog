"""The settings repository (spec section 4)."""

import threading
from datetime import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import StatementError

from novelhog.repo import Repo, db
from novelhog.repo.schema import settings as settings_table
from tests.conftest import FakeClock


class TestGet:
    def test_get__returns_the_stored_dict_or_none(self, repo: Repo) -> None:
        assert repo.settings.get("vapid") is None
        repo.settings.put_if_absent("vapid", {"public_key": "p"})
        assert repo.settings.get("vapid") == {"public_key": "p"}


class TestPutIfAbsent:
    def test_put_if_absent__stores_and_returns_true_when_missing(self, repo: Repo) -> None:
        assert repo.settings.put_if_absent("k", {"a": 1}) is True
        assert repo.settings.get("k") == {"a": 1}

    def test_put_if_absent__keeps_the_value_and_returns_false_when_present(
        self, repo: Repo
    ) -> None:
        repo.settings.put_if_absent("k", {"a": 1})
        assert repo.settings.put_if_absent("k", {"a": 2}) is False
        assert repo.settings.get("k") == {"a": 1}

    def test_put_if_absent__exactly_one_of_two_racing_connections_wins(self, repo: Repo) -> None:
        barrier = threading.Barrier(2)
        results: list[bool] = []

        def racer(n: int) -> None:
            barrier.wait(timeout=30)
            results.append(repo.settings.put_if_absent("k", {"n": n}))

        threads = [threading.Thread(target=racer, args=(n,)) for n in (1, 2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        assert sorted(results) == [False, True]


class TestOverrides__WithStoredSettingsAndAVapidRow:
    def test_overrides__returns_only_the_config_values_by_key(self, repo: Repo) -> None:
        repo.settings.put_if_absent("vapid", {"public_key": "p"})
        repo.settings.update_overrides({"request_delay": 2.5, "vapid_subject": "mailto:a@b.c"})
        assert repo.settings.overrides() == {"request_delay": 2.5, "vapid_subject": "mailto:a@b.c"}


class TestOverrides__WithAMalformedRow:
    def test_overrides__returns_none_for_that_key(self, repo: Repo) -> None:
        repo.settings.put_if_absent("config.request_delay", {"other": 1})
        assert repo.settings.overrides() == {"request_delay": None}


class TestOverrides__WithNothingStored:
    def test_overrides__returns_an_empty_dict(self, repo: Repo) -> None:
        assert repo.settings.overrides() == {}


def _updated_at(repo: Repo, key: str) -> datetime:
    with db.read(repo.engine) as conn:
        statement = select(settings_table.c.updated_at).where(settings_table.c.key == key)
        found: datetime = conn.execute(statement).scalar_one()
        return found


class TestUpdateOverrides__WithNewExistingAndResetKeys:
    @pytest.fixture(autouse=True)
    def _change(self, repo: Repo, clock: FakeClock) -> None:
        repo.settings.put_if_absent("vapid", {"public_key": "p"})
        repo.settings.update_overrides({"max_toc_pages": 5, "image_max_dimension": 0})
        self.now = clock.advance(seconds=60)
        repo.settings.update_overrides(
            {"request_delay": 2.0, "max_toc_pages": 7, "image_max_dimension": None}
        )

    def test_update_overrides__stores_the_new_value(self, repo: Repo) -> None:
        assert repo.settings.overrides()["request_delay"] == 2.0

    def test_update_overrides__replaces_the_existing_value_and_its_time(self, repo: Repo) -> None:
        assert repo.settings.overrides()["max_toc_pages"] == 7
        assert _updated_at(repo, "config.max_toc_pages") == self.now

    def test_update_overrides__deletes_the_reset_row(self, repo: Repo) -> None:
        assert repo.settings.get("config.image_max_dimension") is None

    def test_update_overrides__leaves_the_vapid_row_unchanged(self, repo: Repo) -> None:
        assert repo.settings.get("vapid") == {"public_key": "p"}


class TestUpdateOverrides__WithAResetOfAKeyThatIsNotStored:
    def test_update_overrides__changes_nothing(self, repo: Repo) -> None:
        repo.settings.update_overrides({"max_toc_pages": 5})
        repo.settings.update_overrides({"request_delay": None})
        assert repo.settings.overrides() == {"max_toc_pages": 5}


class TestUpdateOverrides__WhenOneValueCannotBeWritten:
    def test_update_overrides__raises_and_stores_none(self, repo: Repo) -> None:
        repo.settings.update_overrides({"image_max_dimension": 800})
        with pytest.raises((StatementError, TypeError)):  # SQLite wraps it, psycopg does not
            repo.settings.update_overrides(
                {"image_max_dimension": None, "max_toc_pages": 5, "request_delay": object()}
            )
        assert repo.settings.overrides() == {"image_max_dimension": 800}
