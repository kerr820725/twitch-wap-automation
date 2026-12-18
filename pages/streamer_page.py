"""
Purpose: page object for a streamer's channel page.

Responsibilities: decide when the page is "fully loaded" (correct channel,
pop-ups handled, video actually playing), recover the way a user would if the
player stays black, record any recovery so the report shows it, and take the
final screenshot.
"""
from __future__ import annotations

import time
from pathlib import Path

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By

from core.base_page import BasePage
from core.exceptions import StreamNotPlayableError
from utils.logger import get_logger

log = get_logger(__name__)


class StreamerPage(BasePage):
    VIDEO_PLAYER = (By.CSS_SELECTOR, "[data-a-target='video-player']")
    HAVE_FUTURE_DATA = 3        # HTMLMediaElement.readyState: enough data to keep playing
    CONTROLS_FADE_SECONDS = 4   # Twitch hides the player controls ~3-4 s after playback starts

    def __init__(self, driver, settings, recorder=None, expected_channel: str = ""):
        super().__init__(driver, settings, recorder)
        self.expected_channel = expected_channel  # login of the channel that was clicked

    @property
    def channel_slug(self) -> str:
        """Last part of the URL, e.g. 'natecasts' for https://m.twitch.tv/natecasts."""
        return self.driver.current_url.rstrip("/").split("/")[-1].split("?")[0]

    def is_expected_channel(self) -> bool:
        """True when the open page is the channel that was clicked (login name in the URL)."""
        return self.channel_slug.lower() == self.expected_channel.lower() != ""

    def video_state(self) -> dict:
        """Current state of the stream's <video> element ({} if there is none yet)."""
        return self.driver.execute_script(
            "const v = document.querySelector(\"[data-a-target='video-player'] video\") "
            "|| document.querySelector('video');"
            "return v ? {ready: v.readyState, paused: v.paused, w: v.videoWidth, t: v.currentTime} : {};"
        )

    def wait_until_loaded(self) -> StreamerPage:
        """'Fully loaded' means, in order:
        1. the document finished loading and the URL is the chosen channel,
        2. the video player is visible,
        3. the <video> has enough data to play and real frames (width > 0),
        4. right before the screenshot, the stream is really playing (time moving).
        Pop-ups are re-checked inside step 3, because the mature-content gate only
        appears after the player has started loading."""
        self.wait_for_document_ready()
        self.wait_until(lambda _d: self.is_expected_channel(),
                        f"Did not navigate to the '{self.expected_channel}' channel page")
        self.popups.dismiss_all()
        self.wait_visible(self.VIDEO_PLAYER, "Video player", self.timeouts.page_load)
        self._wait_for_playable_video()
        # Wait for the player controls to fade so the screenshot shows the stream.
        time.sleep(self.CONTROLS_FADE_SECONDS)
        self.popups.dismiss_all()  # last sweep right before capturing
        self.wait_until(self._is_advancing(), "Video to keep playing (currentTime moving forward)",
                        self.timeouts.video_attempt)
        log.info("Streamer page loaded: %s | video=%s", self.channel_slug, self.video_state())
        self.snap("streamer_loaded")
        return self

    def _is_advancing(self):
        """Wait condition: the stream is playing - not paused and currentTime moved
        past where it was when the wait started. A live stream can rebuffer for a
        moment, so "playing" is judged over time, not from a single reading."""
        start = self.video_state().get("t", 0)

        def condition(_driver=None):
            state = self.video_state()
            return not state.get("paused", True) and state.get("t", 0) > start
        return condition

    def is_playing(self) -> bool:
        """True if the stream plays (time moves forward) within timeouts.video_attempt."""
        try:
            self.wait_until(self._is_advancing(), "Video to be playing", self.timeouts.video_attempt)
            return True
        except TimeoutException:
            return False

    # ------------------------------------------------- video + recovery steps
    def _video_playable(self, _driver=None) -> bool:
        self.popups.dismiss_all()
        state = self.video_state()
        return state.get("ready", 0) >= self.HAVE_FUTURE_DATA and state.get("w", 0) > 0

    def _tap_player(self) -> None:
        """What a user does when the player stays black: tap it to start playback."""
        self.click(self.VIDEO_PLAYER)

    def _reload_page(self) -> None:
        """Last resort: reload the channel page, as a user would."""
        self.driver.refresh()
        self.wait_for_document_ready()
        self.popups.dismiss_all()
        self.wait_visible(self.VIDEO_PLAYER, "Video player after reload", self.timeouts.page_load)

    def _wait_for_playable_video(self) -> None:
        """Wait for the video. If the player stays black (it happens now and then on
        Twitch), try what a user would - tap the player, then reload - before failing.
        Each attempt waits timeouts.video_attempt seconds. Every recovery that was
        needed is recorded in self.recoveries, so a pass that needed help is visible
        in the report instead of being hidden."""
        attempts = [("wait", None), ("tap player", self._tap_player), ("reload page", self._reload_page)]
        seconds = self.timeouts.video_attempt
        for name, recover in attempts:
            if recover:
                message = f"No playable video after {seconds}s - tried: {name}"
                log.warning(message)
                self.recoveries.append(message)
                recover()
            try:
                self.wait_until(self._video_playable, f"Video not playable ({name})", seconds)
                return
            except TimeoutException:
                log.warning("No playable video after '%s' (%ss); state=%s", name, seconds, self.video_state())
        raise StreamNotPlayableError(
            f"Video never became playable after wait, tap and reload "
            f"({len(attempts)} x {seconds}s); state={self.video_state()}"
        )

    def take_screenshot(self, prefix: str = "streamer") -> Path:
        return self.screenshot(f"{prefix}_{self.channel_slug}")
