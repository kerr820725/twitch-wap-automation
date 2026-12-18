"""
Purpose: name the steps of a test, so a failure says which step broke and why
in one line, instead of only a Selenium stack trace.

Usage:
    with step(request, "3. Input the query"):
        ...
Every step is logged when it starts and recorded with its result and duration;
conftest.py turns those records into a "Steps" table at the top of each test in
report.html, with a one-line reason on the step that failed.
"""
import time
from contextlib import contextmanager

from utils.logger import get_logger

log = get_logger(__name__)


def short_reason(exc: BaseException) -> str:
    """First line of an exception, without Selenium's 'Message:' prefix and stack trace."""
    text = getattr(exc, "msg", None) or str(exc) or type(exc).__name__
    first = text.strip().splitlines()[0] if text.strip() else type(exc).__name__
    first = first.split("; For documentation on this error")[0]  # Selenium's help-link suffix
    return f"{type(exc).__name__}: {first}"


@contextmanager
def step(request, title: str):
    log.info("STEP %s", title)
    started = time.monotonic()

    def record(result: str, reason: str = "") -> None:
        seconds = round(time.monotonic() - started, 1)
        request.node.user_properties.append(("step", (title, result, seconds, reason)))

    try:
        yield
    except Exception as exc:
        reason = short_reason(exc)
        log.error("STEP FAILED %s -> %s", title, reason)
        record("Failed", reason)
        raise
    record("Passed")
