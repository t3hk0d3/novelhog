"""Settings the web page shows and edits: ranges, precedence and conflicts (settings spec 4, 5)."""

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum

from novelhog.domain.errors import ValidationFailed

type Value = int | float | str | None

MIN_INTERVAL = "refresh_min_interval"
MAX_INTERVAL = "refresh_max_interval"

_DELAY = "request_delay"
_DIMENSION = "image_max_dimension"
_CONTACT = "vapid_subject"
_PUBLIC_URL = "public_url"
_SMALLEST_DIMENSION = 100
_MAX_TEXT = 200
_DOMAIN = r"[a-z0-9-]+(\.[a-z0-9-]+)+"
# No looser than `py_vapid`, which refuses to sign for any other contact. The name is printable
# ASCII without "@": NUL cannot be stored in PostgreSQL, nor half a surrogate pair be sent.
_CONTACT_FORM = re.compile(
    rf"mailto:[!-?A-~]+@{_DOMAIN}|https://{_DOMAIN}", re.IGNORECASE | re.ASCII
)

# An origin: the app is always served from the root, and links are built by appending a path.
_PUBLIC_URL_FORM = re.compile(
    r"https://[a-z0-9-]+(\.[a-z0-9-]+)*(:[0-9]{1,5})?/?", re.IGNORECASE | re.ASCII
)
_TEXTS = {
    _CONTACT: (_CONTACT_FORM, "Must be mailto:name@example.com or https://example.com"),
    _PUBLIC_URL: (_PUBLIC_URL_FORM, "Must be an address like https://novels.example.com"),
}


class Source(StrEnum):
    """Where a setting's value comes from, highest precedence first."""

    ENV = "env"
    DATABASE = "database"
    DEFAULT = "default"


@dataclass(frozen=True)
class SettingSpec:
    """A setting the page shows; the range applies to stored values, not to the environment."""

    key: str
    editable: bool = True
    minimum: float | None = None
    maximum: float | None = None


SHOWN: tuple[SettingSpec, ...] = (
    SettingSpec(MIN_INTERVAL, minimum=900, maximum=31536000),
    SettingSpec(MAX_INTERVAL, minimum=900, maximum=31536000),
    SettingSpec(_DELAY, minimum=0, maximum=3600),
    SettingSpec("max_toc_pages", minimum=1, maximum=100000),
    SettingSpec("max_image_bytes", minimum=1024, maximum=52428800),
    SettingSpec("max_image_pixels", minimum=10000, maximum=200000000),
    SettingSpec(_DIMENSION, minimum=0, maximum=20000),
    SettingSpec(_CONTACT),
    # A saved one is for notifications only: the host check trusts just the environment's.
    SettingSpec(_PUBLIC_URL),
    SettingSpec("allowed_hosts", editable=False),
    SettingSpec("allow_private_fetch", editable=False),
)
_EDITABLE = {spec.key: spec for spec in SHOWN if spec.editable}


@dataclass(frozen=True)
class Resolved:
    """The effective editable values, every shown setting's source, and the skipped stored keys."""

    values: Mapping[str, Value]
    sources: Mapping[str, Source]
    ignored: tuple[str, ...]


def _invalid(key: str, message: str) -> ValidationFailed:
    return ValidationFailed("invalid_setting", message, {"key": key})


def require_editable(key: str) -> SettingSpec:
    """Return the editable setting `key`, or raise `ValidationFailed`."""
    spec = _EDITABLE.get(key)
    if spec is None:
        raise ValidationFailed(  # noqa: TRY003
            "setting_not_editable", "This setting cannot be changed here", {"key": key}
        )
    return spec


def _text(key: str, value: object) -> str:
    form, message = _TEXTS[key]
    if not isinstance(value, str) or len(value) > _MAX_TEXT or form.fullmatch(value) is None:
        raise _invalid(key, message)
    return value


def validate(key: str, value: object) -> Value:
    """Return `value` in the setting's type, or raise `ValidationFailed` naming the key."""
    spec = require_editable(key)
    if spec.minimum is None or spec.maximum is None:
        return _text(key, value)
    whole = key != _DELAY
    if isinstance(value, bool) or not isinstance(value, int if whole else (int, float)):
        raise _invalid(key, "Must be a whole number" if whole else "Must be a number")
    # NaN fails every comparison, so it is out of range too.
    if not spec.minimum <= value <= spec.maximum:
        raise _invalid(key, f"Must be between {spec.minimum:g} and {spec.maximum:.10g}")
    if key == _DIMENSION and 0 < value < _SMALLEST_DIMENSION:
        raise _invalid(key, f"Must be 0 (off) or at least {_SMALLEST_DIMENSION}")
    return value if whole else float(value)


def _merge(
    base: Mapping[str, object], env_keys: Collection[str], stored: Mapping[str, object]
) -> tuple[dict[str, Value], dict[str, Source], tuple[str, ...]]:
    """Apply the precedence, before the conflict rule for the refresh bounds."""
    values: dict[str, Value] = {key: base[key] for key in _EDITABLE}  # type: ignore[misc]
    sources = {spec.key: Source.ENV if spec.key in env_keys else Source.DEFAULT for spec in SHOWN}
    ignored: list[str] = []
    for key, raw in stored.items():
        try:
            value = validate(key, raw)
        except ValidationFailed:
            ignored.append(key)
            continue
        if sources[key] is not Source.ENV:
            values[key] = value
            sources[key] = Source.DATABASE
    return values, sources, tuple(ignored)


def _bounds(values: Mapping[str, Value]) -> tuple[int, int]:
    low, high = values[MIN_INTERVAL], values[MAX_INTERVAL]
    if not isinstance(low, int) or not isinstance(high, int):  # pragma: no cover - always ints
        msg = "the refresh bounds must be whole numbers"
        raise TypeError(msg)
    return low, high


def resolve(
    base: Mapping[str, object], env_keys: Collection[str], stored: Mapping[str, object]
) -> Resolved:
    """Merge `stored` under the environment. `base` holds the environment's values or defaults.

    A stored bound that conflicts with the other one gives way to it; of two stored bounds the
    minimum does. A conflict without a stored bound is left alone.
    """
    values, sources, ignored = _merge(base, env_keys, stored)
    low, high = _bounds(values)
    if low > high:
        if sources[MIN_INTERVAL] is Source.DATABASE:
            values[MIN_INTERVAL] = high
        elif sources[MAX_INTERVAL] is Source.DATABASE:
            values[MAX_INTERVAL] = low
    return Resolved(values, sources, ignored)


def check_bounds(
    base: Mapping[str, object],
    env_keys: Collection[str],
    stored: Mapping[str, object],
    changed: Collection[str],
) -> None:
    """Raise `ValidationFailed` if changing `changed` leaves the minimum above the maximum.

    `stored` is the state after the change. The values are compared before the conflict rule of
    `resolve`, which would hide the conflict.
    """
    values, _, _ = _merge(base, env_keys, stored)
    low, high = _bounds(values)
    if low <= high:
        return
    if MIN_INTERVAL in changed:
        raise _invalid(MIN_INTERVAL, "Must not be above the longest refresh interval")
    if MAX_INTERVAL in changed:
        raise _invalid(MAX_INTERVAL, "Must not be below the shortest refresh interval")
