"""
Purpose: the parent class of every page object.

It holds the *how* of browser interaction - explicit waits, clicks that recover
from pop-ups, scrolling, screenshots - so page classes only describe *what* is on
their screen.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from selenium.common.exceptions import (
    ElementNotInteractableException,
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from components.popups import PopupHandler
from config.settings import ARTIFACTS_DIR, Settings
from utils.logger import get_logger

Locator = tuple[str, str]      # e.g. (By.CSS_SELECTOR, "input[type='search']")
log = get_logger(__name__)


class BasePage:
    POLL_INTERVAL = 0.3          # seconds between re-checks of a wait condition
    SCROLL_SETTLE_SECONDS = 1.0  # pause after a scroll so lazy-loaded results can appear

    def __init__(self, driver: WebDriver, settings: Settings, recorder=None):
        self.driver = driver
        self.settings = settings
        self.timeouts = settings.timeouts
        self.popups = PopupHandler(driver)  # shared pop-up handling for every page
        self.recorder = recorder            # GifRecorder when --record-gif is set, else None
        self.recoveries = []                # recovery steps a page needed; shown in the report

    # ------------------------------------------------------------------ waits
    # Every wait below raises TimeoutException with a message that says WHAT was
    # awaited and for HOW LONG, so a failure in the report is readable on its own.
    def wait(self, timeout: float | None = None) -> WebDriverWait:
        """WebDriverWait that tolerates elements being re-rendered while we wait."""
        return WebDriverWait(
            self.driver,
            timeout or self.timeouts.element,
            poll_frequency=self.POLL_INTERVAL,
            ignored_exceptions=(StaleElementReferenceException,),
        )

    def wait_visible(self, locator: Locator, what: str, timeout: float | None = None) -> WebElement:
        """Wait until `locator` is visible. `what` names it in the timeout message."""
        seconds = timeout or self.timeouts.element
        return self.wait(seconds).until(
            EC.visibility_of_element_located(locator),
            f"{what} was not visible after {seconds}s (locator {locator})",
        )

    def wait_clickable(self, locator: Locator, what: str, timeout: float | None = None) -> WebElement:
        """Wait until `locator` can be clicked. `what` names it in the timeout message."""
        seconds = timeout or self.timeouts.element
        return self.wait(seconds).until(
            EC.element_to_be_clickable(locator),
            f"{what} was not clickable after {seconds}s (locator {locator})",
        )

    def wait_until(self, condition: Callable, what: str, timeout: float | None = None):
        """Wait for any custom condition. `what` describes it in the timeout message."""
        seconds = timeout or self.timeouts.element
        return self.wait(seconds).until(condition, f"{what} (waited {seconds}s)")

    def open_url(self, url: str) -> None:
        """driver.get() with a readable error if the page does not load in time."""
        try:
            self.driver.get(url)
        except TimeoutException as exc:
            raise TimeoutException(
                f"Page did not load within {self.timeouts.page_load}s: {url}") from exc
        self.wait_for_document_ready()

    def wait_for_document_ready(self) -> None:
        """Wait until the HTML is parsed. Not "complete": live video keeps loading forever."""
        self.wait_until(
            lambda d: d.execute_script("return document.readyState") != "loading",
            "Page HTML was never parsed (document.readyState)",
            self.timeouts.page_load,
        )

    def find_first_visible(self, locators: list[Locator], what: str,
                           timeout: float | None = None) -> WebElement:
        """Try several locators in order and return the first visible match.
        Twitch changes its markup often, so important elements get a fallback chain."""
        seconds = timeout or self.timeouts.element
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            for locator in locators:
                for element in self.driver.find_elements(*locator):
                    try:
                        if element.is_displayed():
                            return element
                    except StaleElementReferenceException:
                        continue  # element re-rendered; the next pass will find the new one
            time.sleep(self.POLL_INTERVAL)
        raise TimeoutException(f"{what} was not visible after {seconds}s; tried {locators}")

    # ---------------------------------------------------------------- actions
    def click(self, target: WebElement | Locator, retries: int = 2) -> None:
        """Scroll the element into view and click it. If an overlay intercepts the
        click, dismiss pop-ups and try again (up to `retries` more times)."""
        for attempt in range(retries + 1):
            element = self.wait_clickable(target, "Element to click") if isinstance(target, tuple) else target
            try:
                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
                element.click()
                return
            except ElementClickInterceptedException:
                log.warning("Click intercepted (attempt %s) - dismissing pop-ups", attempt + 1)
                self.popups.dismiss_all()
            except StaleElementReferenceException:
                if not isinstance(target, tuple):
                    raise  # a stale WebElement cannot be re-found; a locator can
        raise ElementClickInterceptedException(f"Could not click {target}")

    def type_text(self, locator: Locator, text: str, what: str) -> WebElement:
        """Type into a field. A field can be on screen but not accept input yet (still
        animating in, re-rendered, or under a pop-up), so keep trying until the timeout."""
        seconds = self.timeouts.element
        deadline = time.monotonic() + seconds
        while True:
            element = self.wait_clickable(locator, what)
            try:
                element.clear()
                element.send_keys(text)
                return element
            except (ElementNotInteractableException, StaleElementReferenceException):
                if time.monotonic() > deadline:
                    raise TimeoutException(
                        f"{what} was on screen but did not accept typing after {seconds}s "
                        f"(locator {locator})") from None
                self.popups.dismiss_all()
                time.sleep(self.POLL_INTERVAL)

    def scroll_down(self, times: int = 1, ratio: float = 0.8) -> None:
        """Scroll `times` steps of `ratio` x viewport height. After each step, pause
        (SCROLL_SETTLE_SECONDS) so lazy-loaded results can appear."""
        for i in range(times):
            self.driver.execute_script("window.scrollBy(0, window.innerHeight * arguments[0]);", ratio)
            time.sleep(self.SCROLL_SETTLE_SECONDS)
            log.info("Scrolled down %s/%s (scrollY=%s)", i + 1, times, self.scroll_y)
            self.snap(f"scroll_{i + 1}")

    # --------------------------------------------------------------- evidence
    def screenshot(self, name: str) -> Path:
        """Save a full screenshot to artifacts/<timestamp>_<name>.png."""
        ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        path = ARTIFACTS_DIR / f"{time.strftime('%Y%m%d_%H%M%S')}_{name}.png"
        self.driver.save_screenshot(str(path))
        log.info("Screenshot saved: %s", path)
        return path

    def snap(self, label: str) -> None:
        """Add a frame to the GIF recording, if recording is on."""
        if self.recorder:
            self.recorder.capture(self.driver, label)

    # ------------------------------------------------- state read by the tests
    @property
    def current_host(self) -> str:
        """Host of the page that is open, e.g. 'm.twitch.tv'."""
        return urlparse(self.driver.current_url).hostname or ""

    @property
    def scroll_y(self) -> int:
        """How far the page is scrolled down, in pixels."""
        return int(self.driver.execute_script("return Math.round(window.scrollY)"))

    def is_mobile_layout(self) -> bool:
        """True when a mobile user agent and a phone-sized viewport are in use."""
        return bool(self.driver.execute_script(
            "return /Mobile|Android|iPhone/.test(navigator.userAgent) && window.innerWidth < 600"
        ))
