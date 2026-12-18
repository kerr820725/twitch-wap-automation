"""
Purpose: page object for a Twitch category page (e.g. /directory/category/starcraft-ii).

Responsibilities: report which category is open, and open the first live channel
that is fully visible on screen.
"""
from __future__ import annotations

from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By

from core.base_page import BasePage
from core.exceptions import NoResultsError
from pages.streamer_page import StreamerPage
from utils.logger import get_logger

log = get_logger(__name__)


class CategoryPage(BasePage):
    TITLE = (By.CSS_SELECTOR, "main h1")
    # One live channel = an <article> whose title link points to the channel (/<login>).
    LIVE_CARDS = (By.XPATH, "//main//article[.//a[.//h2]]")
    CARD_LINK = (By.XPATH, ".//a[.//h2]")

    def wait_until_loaded(self) -> CategoryPage:
        self.wait_visible(self.TITLE, "Category title")
        self.wait_visible(self.LIVE_CARDS, "Live channels in the category")
        self.popups.dismiss_all()
        self.snap("category")
        return self

    @property
    def title(self) -> str:
        """The category name shown at the top, e.g. 'StarCraft II'."""
        return self.driver.find_element(*self.TITLE).text.strip()

    def _first_visible_card(self):
        """The top-most live channel card fully inside the viewport,
        i.e. what a user would tap after scrolling."""
        viewport = self.driver.execute_script("return window.innerHeight")
        scroll_y = self.scroll_y
        for card in self.driver.find_elements(*self.LIVE_CARDS):
            try:
                rect = card.rect
                top = rect["y"] - scroll_y
                if card.is_displayed() and top >= 0 and top + rect["height"] <= viewport:
                    return card
            except StaleElementReferenceException:
                continue  # list re-rendered while reading; try the next card
        return None

    def select_streamer(self) -> StreamerPage:
        """Open the first fully visible live channel."""
        card = self._first_visible_card()
        if card is None:
            raise NoResultsError("No live channel is fully visible on screen to select")
        link = card.find_element(*self.CARD_LINK)
        login = link.get_attribute("href").rstrip("/").split("/")[-1]
        log.info("Selecting streamer '%s'", login)
        self.click(link)
        return StreamerPage(self.driver, self.settings, self.recorder, expected_channel=login)
