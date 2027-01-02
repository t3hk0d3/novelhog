"""The effective settings: the environment's, then the database's, then the defaults.

The environment never changes while a process runs; the values saved on the settings page do, so
long-lived components ask a `SettingsSource` instead of keeping a copy (settings spec section 5).
"""

import threading
from dataclasses import replace
from typing import Any

from novelhog.config import Settings
from novelhog.domain.app_settings import SHOWN, Resolved, resolve
from novelhog.domain.refresh import RefreshBounds
from novelhog.repo.settings import Settings as SettingsStore


class SettingsSource:
    """Holds the current snapshot; only `reload` reads the database."""

    def __init__(self, environment: Settings, store: SettingsStore | None = None) -> None:
        self._environment = environment
        self._store = store
        # What applies without stored values: the environment's, or the defaults.
        self.base = {spec.key: getattr(environment, spec.key) for spec in SHOWN}
        self._lock = threading.Lock()
        self._snapshot = (environment, self._resolve({}))

    @property
    def environment(self) -> Settings:
        """The settings without the database's values."""
        return self._environment

    def current(self) -> Settings:
        """Return the settings of the last reload, or the environment's before the first one."""
        return self._snapshot[0]

    def resolved(self) -> Resolved:
        """Return the current values with their sources and the stored keys that were skipped."""
        return self._snapshot[1]

    def refresh_bounds(self) -> RefreshBounds:
        """Return the current refresh bounds."""
        settings = self.current()
        return RefreshBounds(settings.refresh_min_interval, settings.refresh_max_interval)

    def reload(self) -> Settings:
        """Read the stored values and return the new settings; on an error nothing changes."""
        if self._store is None:
            return self.current()
        with self._lock:  # so a slow older read cannot replace a newer one
            resolved = self._resolve(self._store.overrides())
            values: dict[str, Any] = dict(resolved.values)
            settings = replace(self._environment, **values)
            self._snapshot = (settings, resolved)
        return settings

    def _resolve(self, stored: dict[str, object]) -> Resolved:
        return resolve(self.base, self._environment.env_keys, stored)
