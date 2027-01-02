"""Database access for novelhog: schema, engine, migrations and the `Repo` facade."""

from collections.abc import Callable
from datetime import datetime

from novelhog.domain.refresh import RefreshBounds
from novelhog.repo import db
from novelhog.repo.chapters import Chapters
from novelhog.repo.consumers import Consumers
from novelhog.repo.contents import Contents
from novelhog.repo.context import RepoContext
from novelhog.repo.db import Busy, Revisions, SchemaOutdated
from novelhog.repo.events import Events
from novelhog.repo.exports import Exports
from novelhog.repo.hosts import Hosts
from novelhog.repo.novels import Novels
from novelhog.repo.settings import Settings
from novelhog.repo.subscriptions import Subscriptions
from novelhog.repo.task_kinds import HandlerRegistry
from novelhog.repo.tasks import Tasks
from novelhog.repo.trash import Trash
from novelhog.repo.types import utcnow
from novelhog.repo.work import Work

__all__ = ["Busy", "Repo", "Revisions", "SchemaOutdated", "utcnow"]


class Repo:
    """Entry point to the database; sub-repositories are attributes (later tasks add more)."""

    def __init__(
        self,
        url: str,
        *,
        clock: Callable[[], datetime] = utcnow,
        static_base_url: str = "/static",
        refresh_min_interval: int = 21600,
        refresh_max_interval: int = 2592000,
        handlers: HandlerRegistry | None = None,
    ) -> None:
        """Open the database; `handlers` overrides the task handler registry (tests).

        The two intervals are the refresh bounds until `use_refresh_bounds` is called.
        """
        self.engine = db.create_engine(url)
        self.clock = clock
        self.static_base_url = static_base_url
        fixed = RefreshBounds(refresh_min_interval, refresh_max_interval)
        self._refresh_bounds: Callable[[], RefreshBounds] = lambda: fixed
        self.context = RepoContext(
            engine=self.engine,
            clock=clock,
            static_base_url=static_base_url,
            refresh_bounds=lambda: self._refresh_bounds(),
        )
        self.chapters = Chapters(self.context)
        self.consumers = Consumers(self.context)
        self.contents = Contents(self.context)
        self.events = Events(self.context)
        self.exports = Exports(self.context)
        self.hosts = Hosts(self.context)
        self.novels = Novels(self.context)
        self.settings = Settings(self.context)
        self.subscriptions = Subscriptions(self.context)
        self.tasks = Tasks(self.context, handlers)
        self.trash = Trash(self.context)
        self.work = Work(self.context)

    def use_refresh_bounds(self, bounds: Callable[[], RefreshBounds]) -> None:
        """Ask `bounds` for the refresh bounds from now on, each time they are needed."""
        self._refresh_bounds = bounds

    def migrate(self) -> str:
        """Apply pending migrations and return the head revision."""
        return db.migrate(self.engine)

    def require_current(self) -> None:
        """Raise `SchemaOutdated` unless the schema is at this build's head revision."""
        db.require_current(self.engine)

    def revisions(self) -> Revisions:
        """Return the current and head revisions."""
        return db.revisions(self.engine)

    def optimize(self) -> None:
        """Run SQLite's `PRAGMA optimize` and a truncating WAL checkpoint; no-op on Postgres."""
        db.optimize(self.engine)
