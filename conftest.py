"""
Purpose: pytest wiring - command-line options, fixtures and the failure hook.

Fixtures build what a test needs and hand it over ready to use:
settings -> driver -> home_page (plus an optional GIF recorder).
Tests never create a browser or a page themselves.
"""
import base64
import html
from dataclasses import replace

import pytest

try:
    import pytest_html  # optional: only needed to embed screenshots in the HTML report
except ImportError:
    pytest_html = None

from config.settings import ARTIFACTS_DIR, ROOT_DIR, Settings
from core.driver_factory import create_driver
from pages.home_page import HomePage
from utils.gif_recorder import GifRecorder
from utils.logger import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------- CLI options
def pytest_addoption(parser):
    group = parser.getgroup("twitch")
    group.addoption("--device", default=None, help="Emulated device key from config/devices.py")
    group.addoption("--headless", action="store_true", help="Run Chrome headless")
    group.addoption("--base-url", default=None, help="Override the WAP base URL")
    group.addoption("--record-gif", action="store_true", help="Save a GIF per case to docs/<case id>.gif")


# ------------------------------------------------------------------- fixtures
@pytest.fixture(scope="session")
def settings(request) -> Settings:
    """Defaults/env vars from config/settings.py, overridden by CLI options when given."""
    base = Settings()
    opt = request.config.getoption
    return replace(
        base,
        device=opt("--device") or base.device,
        headless=opt("--headless") or base.headless,
        base_url=opt("--base-url") or base.base_url,
        record_gif=opt("--record-gif") or base.record_gif,
    )


@pytest.fixture
def driver(settings):
    """A fresh mobile-emulated Chrome per test, always closed afterwards."""
    drv = create_driver(settings)
    yield drv
    drv.quit()


@pytest.fixture
def recorder(settings, request):
    """A GifRecorder when --record-gif is set, otherwise None (no recording).
    The GIF is named after the case id, e.g. docs/starcraft_ii.gif."""
    if not settings.record_gif:
        yield None
        return
    callspec = getattr(request.node, "callspec", None)
    name = callspec.id if callspec else request.node.name
    rec = GifRecorder(ROOT_DIR / "docs" / f"{name}.gif")
    yield rec
    rec.save()


@pytest.fixture
def home_page(driver, settings, recorder) -> HomePage:
    """Starting point of every scenario: the Twitch home page object."""
    return HomePage(driver, settings, recorder)


# ---------------------------------------------------------------------- hooks
def _steps_table(steps) -> str:
    """HTML table of (title, result, seconds, reason) rows for report.html."""
    colors = {"Passed": "#dcfce7", "Failed": "#fee2e2"}
    rows = "".join(
        f'<tr style="background:{colors.get(result, "#fff")}">'
        f"<td>{html.escape(title)}</td><td>{result}</td><td>{seconds}s</td>"
        f"<td>{html.escape(reason)}</td></tr>"
        for title, result, seconds, reason in steps
    )
    return ('<table style="border-collapse:collapse;margin:6px 0" border="1" cellpadding="4">'
            "<tr><th>Step</th><th>Result</th><th>Time</th><th>Reason</th></tr>"
            f"{rows}</table>")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """At the end of every browser test, put a screenshot of the screen into the
    HTML report (the streamer page when it passed, the failing screen when it failed).
    On failure the screenshot is also saved to artifacts/ for offline diagnosis."""
    outcome = yield
    report = outcome.get_result()
    drv = item.funcargs.get("driver")
    if report.when != "call" or drv is None:
        return
    png_b64 = drv.get_screenshot_as_base64()
    if pytest_html:  # add to artifacts/report.html
        extras = getattr(report, "extras", [])
        # A table of the test's steps (result, duration, and the reason for a failure).
        steps = [value for key, value in item.user_properties if key == "step"]
        if steps:
            extras.append(pytest_html.extras.html(_steps_table(steps)))
        # Recovery steps the test needed (search reload, tapping a black player) as a warning box.
        for key, steps in item.user_properties:
            if key == "recoveries":
                items = "".join(f"<li>{html.escape(s)}</li>" for s in steps)
                extras.append(pytest_html.extras.html(
                    f'<div style="border:1px solid #d97706;background:#fef3c7;padding:6px 10px">'
                    f"<b>Warning: recovery steps were needed</b><ul>{items}</ul></div>"))
        # The screenshot as a plain <img> under the steps: pytest-html's own image
        # panel shows a tall phone screenshot as an empty box.
        label = "Screen when the test failed" if report.failed else "Screen at end of test"
        extras.append(pytest_html.extras.html(
            f'<div style="margin:6px 0"><b>{label}</b><br>'
            f'<img src="data:image/png;base64,{png_b64}" '
            f'style="width:320px;border:1px solid #ccc"></div>'))
        report.extras = extras
    if report.failed:
        ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        safe_name = item.name.replace("[", "_").replace("]", "")
        path = ARTIFACTS_DIR / f"FAILED_{safe_name}.png"
        path.write_bytes(base64.b64decode(png_b64))
        log.error("Failure screenshot: %s", path)
