"""
Purpose: page object for the Twitch search box and its suggestion list.

Responsibilities: type a query and open the matching category from the
suggestions that appear under the search box.

Why the suggestion and not Enter: for a signed-out, automated browser Twitch's
full results page (/search?term=...) answers "Please try a different keyword"
for every query, while the suggestion list works. Choosing the "StarCraft II"
category suggestion is also what a user does to find live StarCraft II streams.
"""
from __future__ import annotations

import time

from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By

from core.base_page import BasePage
from core.exceptions import NoResultsError
from pages.category_page import CategoryPage
from utils.logger import get_logger

log = get_logger(__name__)


class SearchPage(BasePage):
    SEARCH_INPUT = (By.CSS_SELECTOR, "input[type='search'], input[data-a-target='tw-input']")
    # A category in the suggestion list: a list item linking to /directory/category/<slug>.
    CATEGORY_SUGGESTIONS = (By.XPATH, "//main//li//a[starts-with(@href, '/directory/category/')]")

    def is_search_box_visible(self) -> bool:
        """True once the search box is on screen (checked right after tapping the icon)."""
        try:
            self.wait_visible(self.SEARCH_INPUT, "Search box")
            return True
        except TimeoutException:
            return False

    def search(self, query: str) -> CategoryPage:
        """Type the query and open the category suggestion whose name matches it."""
        log.info("Searching for '%s'", query)
        self.type_text(self.SEARCH_INPUT, query, "Search box")
        self.popups.dismiss_all()  # the "Open in App" sheet tends to slide in around here
        suggestion = self._wait_for_category_suggestion(query)
        self.snap("suggestions")
        log.info("Opening category suggestion '%s'", query)
        self.click(suggestion)
        self.wait_until(lambda d: "/directory/category/" in d.current_url,
                        f"Category page for '{query}' did not open")
        return CategoryPage(self.driver, self.settings, self.recorder).wait_until_loaded()

    def _wait_for_category_suggestion(self, query: str):
        """The suggestion list updates as you type, so poll until a category whose
        name equals the query (ignoring case) is shown."""
        seconds = self.timeouts.element
        deadline = time.monotonic() + seconds
        wanted = query.strip().lower()
        while time.monotonic() < deadline:
            for link in self.driver.find_elements(*self.CATEGORY_SUGGESTIONS):
                try:
                    # The link text holds the name (and the image alt), e.g. "StarCraft II".
                    names = {line.strip().lower() for line in link.text.splitlines()}
                    if link.is_displayed() and wanted in names:
                        return link
                except StaleElementReferenceException:
                    continue  # list re-rendered while reading; poll again
            time.sleep(self.POLL_INTERVAL)
        raise NoResultsError(f"No category named '{query}' was suggested after {seconds}s")
