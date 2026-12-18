"""
Purpose: fast tests of the framework's own logic - no browser, no network.

They cover the parts most likely to break silently: test-data validation, the
recursive pop-up handler (driven by a fake WebDriver), and the check that the
right channel page was opened, and picking the category suggestion. Run them alone with:  pytest -m unit
"""
import pytest

from components.popups import Popup, PopupHandler
from pages.streamer_page import StreamerPage
from utils.data_loader import SearchCase, load_search_cases

pytestmark = pytest.mark.unit


# ----------------------------------------------------------------- test data
def test_data_file_loads_and_ids_are_unique():
    cases = load_search_cases()
    assert cases, "data/search_cases.yaml has no cases"
    assert len({c.id for c in cases}) == len(cases)


def test_case_defaults_are_filled_in():
    case = SearchCase.from_dict({"id": "x", "query": "q"})
    assert (case.scrolls, case.enabled, case.tags) == (2, True, [])


@pytest.mark.parametrize("raw, message", [
    ({"id": "x", "query": "q", "scrolls": -1}, "scrolls cannot be negative"),
    ({"id": "x", "query": "q", "typo": 1}, "unknown field"),
    ({"id": "", "query": "q"}, "required"),
])
def test_invalid_case_is_rejected(raw, message):
    with pytest.raises(ValueError, match=message):
        SearchCase.from_dict(raw)


# ------------------------------------------------------------ pop-up handler
class FakeElement:
    """Stands in for a WebElement: a button that disappears once clicked."""
    def __init__(self, page, name):
        self.page, self.name = page, name

    def is_displayed(self):
        return self.name in self.page.visible

    def is_enabled(self):
        return True


class FakeDriver:
    """Minimal WebDriver: `visible` holds the pop-ups currently on screen.
    `reveals` models a pop-up that only appears after another one is closed."""
    def __init__(self, visible=(), reveals=None, url=""):
        self.visible = list(visible)
        self.reveals = reveals or {}
        self.current_url = url

    def find_elements(self, by, value):
        return [FakeElement(self, value)] if value in self.visible else []

    def execute_script(self, script, element):
        self.visible.remove(element.name)
        self.visible.extend(self.reveals.get(element.name, []))


POPUPS = [Popup("consent", (("css", "consent"),)), Popup("mature", (("css", "mature"),))]


def test_dismiss_all_closes_nested_popups_recursively():
    driver = FakeDriver(visible=["consent"], reveals={"consent": ["mature"]})
    closed = PopupHandler(driver, POPUPS).dismiss_all()
    assert closed == ["consent", "mature"]
    assert driver.visible == []


def test_dismiss_all_with_nothing_visible():
    assert PopupHandler(FakeDriver(), POPUPS).dismiss_all() == []


def test_dismiss_all_stops_at_depth_limit():
    # A pop-up that keeps re-appearing must not loop forever.
    driver = FakeDriver(visible=["consent"], reveals={"consent": ["consent"]})
    closed = PopupHandler(driver, POPUPS).dismiss_all()
    assert len(closed) == PopupHandler.MAX_DEPTH


# ------------------------------------------------------ expected channel check
@pytest.mark.parametrize("url, login, expected", [
    ("https://m.twitch.tv/natecasts", "NateCasts", True),       # same login, different case
    ("https://m.twitch.tv/otherchannel", "natecasts", False),   # a different channel
    ("https://m.twitch.tv/directory/category/x", "natecasts", False),  # still on the category
    ("https://m.twitch.tv/natecasts", "", False),               # nothing was selected
])
def test_is_expected_channel(url, login, expected, settings):
    page = StreamerPage(FakeDriver(url=url), settings, expected_channel=login)
    assert page.is_expected_channel() is expected


# ------------------------------------------------- video recovery (stand-ins)
def _fast_streamer(settings, playable_after):
    """A StreamerPage whose video becomes playable after `playable_after`
    recovery steps (0 = plays at once, 99 = never), with very short waits."""
    from dataclasses import replace
    from config.settings import Timeouts
    fast = replace(settings, timeouts=Timeouts(video_attempt=0.2))
    page = StreamerPage(FakeDriver(url="https://m.twitch.tv/x"), fast, expected_channel="x")
    page.popups.dismiss_all = lambda: []
    page.video_state = lambda: ({"ready": 4, "w": 1280}
                                if len(page.recoveries) >= playable_after else {})
    page._tap_player = lambda: None
    page._reload_page = lambda: None
    return page


def test_video_plays_without_recovery(settings):
    page = _fast_streamer(settings, playable_after=0)
    page._wait_for_playable_video()
    assert page.recoveries == []


def test_video_recovery_is_recorded(settings):
    page = _fast_streamer(settings, playable_after=1)
    page._wait_for_playable_video()
    assert len(page.recoveries) == 1 and "tap player" in page.recoveries[0]


def test_video_never_plays_raises_after_all_attempts(settings):
    from core.exceptions import StreamNotPlayableError
    page = _fast_streamer(settings, playable_after=99)
    with pytest.raises(StreamNotPlayableError, match="wait, tap and reload"):
        page._wait_for_playable_video()
    assert len(page.recoveries) == 2


def test_is_playing_needs_time_to_move_forward(settings):
    page = _fast_streamer(settings, playable_after=0)
    clock = iter([10.0, 10.0, 10.5])     # first reading, a stall, then playback resumes
    page.video_state = lambda: {"paused": False, "t": next(clock, 11.0)}
    assert page.is_playing()


def test_paused_video_is_not_playing(settings):
    page = _fast_streamer(settings, playable_after=0)
    page.video_state = lambda: {"paused": True, "t": 10.0}
    assert not page.is_playing()


# ------------------------------------------------- category suggestion
class FakeLink:
    def __init__(self, text):
        self.text = text

    def is_displayed(self):
        return True


def test_category_suggestion_must_match_query_exactly(settings):
    from pages.search_page import SearchPage
    driver = FakeDriver()
    links = [FakeLink("StarCraft: Remastered"), FakeLink("StarCraft II\nStarCraft II")]
    driver.find_elements = lambda *a: links
    page = SearchPage(driver, settings)
    assert page._wait_for_category_suggestion("starcraft ii").text.startswith("StarCraft II")


def test_no_matching_suggestion_raises(settings):
    from dataclasses import replace
    from config.settings import Timeouts
    from core.exceptions import NoResultsError
    from pages.search_page import SearchPage
    driver = FakeDriver()
    driver.find_elements = lambda *a: [FakeLink("StarCraft: Remastered")]
    page = SearchPage(driver, replace(settings, timeouts=Timeouts(element=0.2)))
    with pytest.raises(NoResultsError, match="No category named 'StarCraft II'"):
        page._wait_for_category_suggestion("StarCraft II")


# ------------------------------------------------- readable step failures
def test_short_reason_drops_selenium_stack_trace():
    from selenium.common.exceptions import TimeoutException
    from utils.steps import short_reason
    exc = TimeoutException("Search box was not visible after 15s", stacktrace=["frame1", "frame2"])
    assert short_reason(exc) == "TimeoutException: Search box was not visible after 15s"


def test_step_records_which_step_failed():
    from types import SimpleNamespace
    from utils.steps import step
    request = SimpleNamespace(node=SimpleNamespace(user_properties=[]))
    with pytest.raises(AssertionError), step(request, "3. Input 'x'"):
        raise AssertionError("Results are for '', expected 'x'")
    title, result, _seconds, reason = request.node.user_properties[0][1]
    assert (title, result, reason) == (
        "3. Input 'x'", "Failed", "AssertionError: Results are for '', expected 'x'")


def test_passed_step_is_recorded():
    from types import SimpleNamespace
    from utils.steps import step
    request = SimpleNamespace(node=SimpleNamespace(user_properties=[]))
    with step(request, "1. Go to Twitch"):
        pass
    assert request.node.user_properties[0][0] == "step"
    assert request.node.user_properties[0][1][1] == "Passed"


# ------------------------------------------------- typing into a field that is not ready yet
def test_type_text_retries_until_field_accepts_input(settings):
    from selenium.common.exceptions import ElementNotInteractableException
    from core.base_page import BasePage

    class Field:
        def __init__(self):
            self.calls, self.value = 0, ""
        def clear(self):
            pass
        def send_keys(self, text):
            self.calls += 1
            if self.calls < 3:
                raise ElementNotInteractableException("element not interactable")
            self.value = text

    field = Field()
    page = BasePage(FakeDriver(), settings)
    page.wait_clickable = lambda locator, what: field
    page.popups.dismiss_all = lambda: []
    page.type_text(("css", "input"), "StarCraft II", "Search box")
    assert field.value == "StarCraft II" and field.calls == 3
