"""
Purpose: framework-specific errors.

Page objects raise these instead of using `assert`, so pages only describe
actions and the tests decide what counts as pass or fail. The names also make
failure reports easier to read than a bare TimeoutException.
"""


class FrameworkError(Exception):
    """Base class for every error raised by this framework."""


class NoResultsError(FrameworkError):
    """A search returned no channel results to select from."""


class StreamNotPlayableError(FrameworkError):
    """The streamer's video never reached a playable state."""
