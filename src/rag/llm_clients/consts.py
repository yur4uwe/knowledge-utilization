"""
Constants and duration utilities for LLM client implementations.
"""

from datetime import timedelta
from typing import Final

DEFAULT_TIMEOUT: Final[timedelta] = timedelta(seconds=45)


def to_seconds(timeout: timedelta | float) -> float:
    """Converts a timedelta or float seconds to a float number of seconds."""
    if isinstance(timeout, timedelta):
        return timeout.total_seconds()
    return float(timeout)
