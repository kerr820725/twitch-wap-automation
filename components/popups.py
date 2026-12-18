"""
Purpose: detect and close optional pop-ups / modals, wherever they appear.

Twitch may show any of these, in any order, or none at all:
  * cookie / privacy consent banner (EU and some regions)
  * mature-content or content-classification gate on a streamer's player
  * "Open in App / Keep using web" bottom sheet on mobile web
  * generic dialogs with a close button

`dismiss_all` is recursive: closing one pop-up can reveal another (e.g. the consent
banner sits on top of the mature-content gate), so after each successful dismissal
it calls itself again until nothing is left or the depth limit is reached.
Supporting a new pop-up = adding one Popup entry to KNOWN_POPUPS.
"""
from __future__ import annotations

from dataclasses import dataclass

from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver

from utils.logger import get_logger

log = get_logger(__name__)
Locator = tuple[str, str]


@dataclass(frozen=True)
class Popup:
    name: str                      # readable name, used in logs and results
    locators: tuple[Locator, ...]  # ways to find the button that closes / accepts it


KNOWN_POPUPS: list[Popup] = [
    Popup("consent banner", (
        (By.CSS_SELECTOR, "[data-a-target='consent-banner-accept']"),
        (By.XPATH, "//button[.//*[normalize-space()='Accept'] or normalize-space()='Accept']"),
    )),
    Popup("mature / content warning gate", (
        (By.CSS_SELECTOR, "[data-a-target='content-classification-gate-overlay-start-watching-button']"),
        (By.CSS_SELECTOR, "[data-a-target='player-overlay-mature-accept']"),
        (By.XPATH, "//button[.//*[normalize-space()='Start Watching']"
                   " or normalize-space()='Start Watching']"),
    )),
    Popup("open-in-app sheet", (
        # Bottom sheet "Open in App / Keep using web": choose to stay on the web.
        (By.XPATH, "//*[normalize-space(text())='Keep using web']"),
        (By.XPATH, "//button[.//*[normalize-space()='Not Now'] or normalize-space()='Not Now']"),
        (By.XPATH, "//button[.//*[normalize-space()='Continue in browser']]"),
    )),
    Popup("generic dialog close", (
        (By.CSS_SELECTOR, "[role='dialog'] button[aria-label='Close']"),
        (By.CSS_SELECTOR, "[aria-modal='true'] button[aria-label='Close']"),
    )),
]


class PopupHandler:
    MAX_DEPTH = 5  # safety limit for the recursion

    def __init__(self, driver: WebDriver, popups: list[Popup] | None = None):
        self.driver = driver
        self.popups = popups or KNOWN_POPUPS  # injectable, e.g. a custom list in unit tests

    def _find_visible(self, popup: Popup):
        """Return the first visible, enabled element for this pop-up, or None."""
        for locator in popup.locators:
            for element in self.driver.find_elements(*locator):
                try:
                    if element.is_displayed() and element.is_enabled():
                        return element
                except WebDriverException:
                    continue  # element vanished between find and check
        return None

    def dismiss_all(self, depth: int = 0) -> list[str]:
        """Close every visible known pop-up. Returns the names of those dismissed."""
        if depth >= self.MAX_DEPTH:
            log.warning("Pop-up depth limit (%s) reached; stopping", self.MAX_DEPTH)
            return []
        for popup in self.popups:
            element = self._find_visible(popup)
            if element is None:
                continue
            try:
                # JS click: works even if another layer partly covers the button.
                self.driver.execute_script("arguments[0].click();", element)
                log.info("Dismissed pop-up: %s", popup.name)
            except WebDriverException as exc:
                log.warning("Failed to dismiss %s: %s", popup.name, exc.msg)
                continue
            # The screen changed: look again for pop-ups it may have revealed.
            return [popup.name, *self.dismiss_all(depth + 1)]
        return []

    def is_any_visible(self) -> bool:
        return any(self._find_visible(p) for p in self.popups)
