"""Adaptive refresh interval (spec section 6.2)."""

import random
from typing import NamedTuple


class RefreshBounds(NamedTuple):
    """The shortest and longest refresh interval in seconds."""

    min_s: int
    max_s: int


def next_interval(current: int, *, found_new: bool, failed: bool, min_s: int, max_s: int) -> int:
    """Return the next interval: the minimum on new chapters, otherwise double within the bounds."""
    if found_new and not failed:
        return min_s
    return min(max(current * 2, min_s), max_s)


def jittered(interval: int, rng: random.Random) -> int:
    """Return `interval` randomised by up to plus or minus 10 percent."""
    low = -(-interval * 9 // 10)
    high = interval * 11 // 10
    return rng.randint(low, high)
