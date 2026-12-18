"""
Purpose: end-to-end test - search Twitch (mobile web) and open a live streamer.

Scenario from the brief, with the check made after each step:
  1 go to Twitch                 -> mobile (WAP) site on the expected host
  2 click the search icon        -> search box is shown
  3 input the query              -> the matching category (from the suggestions) is open
  4 scroll down 2 times          -> the page actually moved down
  5 select one streamer          -> that streamer's page opens
  6 wait until loaded, screenshot-> video playing (time moves), no pop-up left, file saved

The inputs come from data/search_cases.yaml: every entry is one run of this test,
so new cases are added in the data file, not here.
Each step runs inside `with step(...)`, so a failure names the step that broke.
Run one case:  pytest -k starcraft_ii      Run tagged cases:  pytest -m smoke
"""
import warnings
from urllib.parse import urlparse

import pytest

from utils.data_loader import as_pytest_params, load_search_cases
from utils.steps import step


def report_recoveries(request, recoveries):
    """Make recovery steps visible: a pytest warning (terminal summary) and a
    property that conftest.py shows as a warning box in report.html."""
    for recovery in recoveries:
        warnings.warn(UserWarning(f"[{request.node.callspec.id}] {recovery}"), stacklevel=2)
    if recoveries:
        request.node.user_properties.append(("recoveries", list(recoveries)))


@pytest.mark.wap
@pytest.mark.parametrize("case", as_pytest_params(load_search_cases()))
def test_search_and_open_streamer(home_page, settings, case, request):
    with step(request, "1. Go to Twitch (mobile web)"):
        home = home_page.open()
        expected_host = urlparse(settings.base_url).hostname
        assert home.current_host == expected_host, f"Opened {home.current_host}, expected {expected_host}"
        assert home.is_mobile_layout(), "Desktop site was served instead of the mobile (WAP) site"

    with step(request, "2. Click the search icon"):
        search = home.tap_search_icon()
        assert search.is_search_box_visible(), "Search box did not appear after tapping the search icon"

    with step(request, f"3. Input '{case.query}'"):
        category = search.search(case.query)
        assert category.title.lower() == case.query.lower(), \
            f"Opened category '{category.title}', expected '{case.query}'"

    with step(request, f"4. Scroll down {case.scrolls} times"):
        before = category.scroll_y
        category.scroll_down(times=case.scrolls)
        assert category.scroll_y > before, f"Page did not scroll (scrollY stayed at {before})"

    with step(request, "5. Select one streamer"):
        # the first live channel fully visible after scrolling
        streamer = category.select_streamer()

    with step(request, "6. Wait until the streamer page is loaded, take a screenshot"):
        try:
            streamer.wait_until_loaded()
        finally:
            # Any recovery the player needed (tap / reload) is shown as a warning in
            # the report and the terminal, whether the test then passed or failed.
            report_recoveries(request, streamer.recoveries)
        shot = streamer.take_screenshot(prefix=case.id)

        assert streamer.is_expected_channel(), \
            f"Opened '{streamer.channel_slug}', expected '{streamer.expected_channel}'"
        assert streamer.is_playing(), f"Video is not playing: {streamer.video_state()}"
        assert not streamer.popups.is_any_visible(), "A pop-up is still covering the streamer page"
        assert shot.exists() and shot.stat().st_size > 0, "Screenshot was not written"
