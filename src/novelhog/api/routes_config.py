"""`GET` and `PATCH /api/v1/config`: the settings the web page shows and edits (settings spec 6)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from novelhog import config, vapid
from novelhog.api.deps import get_repo, get_source
from novelhog.api.schemas import ConfigItem, ConfigOut, ConfigPatch, ErrorBody
from novelhog.domain.app_settings import SHOWN, Value, check_bounds, require_editable, validate
from novelhog.domain.errors import Conflict
from novelhog.repo import Repo
from novelhog.settings_source import SettingsSource

router = APIRouter()

RepoDep = Annotated[Repo, Depends(get_repo)]
SourceDep = Annotated[SettingsSource, Depends(get_source)]

_FORBIDDEN: dict[int | str, dict[str, Any]] = {403: {"model": ErrorBody}}


def _current(source: SettingsSource) -> ConfigOut:
    """The shown settings of the last reload."""
    settings, defaults = source.current(), config.load({})
    sources = source.resolved().sources
    return ConfigOut(
        items=[
            ConfigItem(
                key=spec.key,
                variable=config.variable(spec.key),
                value=_wire(getattr(settings, spec.key)),
                default=_wire(getattr(defaults, spec.key)),
                source=sources[spec.key],
                editable=spec.editable,
                min=spec.minimum,
                max=spec.maximum,
            )
            for spec in SHOWN
        ]
    )


def _wire(value: Any) -> Any:
    return list(value) if isinstance(value, tuple) else value


def _checked(body: ConfigPatch, source: SettingsSource, repo: Repo) -> dict[str, Value]:
    """Return the changes with validated values, or raise for the first problem."""
    for key in body.values:
        require_editable(key)
    env_keys = source.environment.env_keys
    for key in body.values:
        if key in env_keys:
            name = config.variable(key)
            raise Conflict(
                "setting_locked", f"This setting is set by {name}", {"key": key, "variable": name}
            )
    changes = {
        key: None if value is None else validate(key, value) for key, value in body.values.items()
    }
    after = {
        key: value
        for key, value in (repo.settings.overrides() | changes).items()
        if not (key in changes and value is None)
    }
    check_bounds(source.base, env_keys, after, changes)
    return changes


@router.get("/config", operation_id="get_config", response_model=ConfigOut, responses=_FORBIDDEN)
def get_config(source: SourceDep) -> ConfigOut:
    """Return every setting the page shows with its value, default and source."""
    source.reload()
    return _current(source)


@router.patch(
    "/config",
    operation_id="update_config",
    response_model=ConfigOut,
    responses={**_FORBIDDEN, 409: {"model": ErrorBody}, 422: {"model": ErrorBody}},
)
def update_config(body: ConfigPatch, source: SourceDep, repo: RepoDep) -> ConfigOut:
    """Store the given values, null removing one; changes everything or nothing."""
    repo.settings.update_overrides(_checked(body, source, repo))
    if source.reload().webpush_enabled:
        vapid.ensure_keys(repo)
    return _current(source)
