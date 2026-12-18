"""
Purpose: page object for the Twitch mobile home page (https://m.twitch.tv).

Responsibilities: open the site and tap the search icon, which leads to the
SearchPage.
"""
from __future__ import annotations

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By

from core.base_page import BasePage
from pages.search_page import SearchPage
from utils.logger import get_logger

log = get_logger(__name__)


class HomePage(BasePage):
    # Ordered fallback chain: the header search icon first, then the bottom
    # "Browse" tab (magnifier icon), which opens a page with the search box.
    SEARCH_ICON = (
        (By.CSS_SELECTOR, "header a[href^='/search']"),
        (By.CSS_SELECTOR, "header [aria-label*='Search' i]"),
        (By.CSS_SELECTOR, "a[href='/directory']"),
        (By.XPATH, "//a[.//*[normalize-space()='Browse']]"),
    )
    # Soft wait: the skeleton only affects how the first GIF frame looks, so the
    # test continues if content is still loading after this long.
    CONTENT_LOAD_SECONDS = 10
    # Present only after the grey loading skeleton is replaced by real content.
    CONTENT_LOADED = (By.CSS_SELECTOR, "main a[href^='/directory/category'], main img[src*='jtvnw']")

    def open(self) -> HomePage:
        """Load the home page, wait for real content and close any pop-ups."""
        log.info("Opening %s", self.settings.base_url)
        self.open_url(self.settings.base_url)
        try:
            self.wait_visible(self.CONTENT_LOADED, "Home page content", self.CONTENT_LOAD_SECONDS)
        except TimeoutException:
            log.warning("Home content still loading after %ss - continuing", self.CONTENT_LOAD_SECONDS)
        self.popups.dismiss_all()
        self.snap("home")
        return self

    def tap_search_icon(self) -> SearchPage:
        icon = self.find_first_visible(self.SEARCH_ICON, "Search icon")
        log.info("Tapping search icon")
        self.click(icon)
        self.popups.dismiss_all()
        return SearchPage(self.driver, self.settings, self.recorder)
