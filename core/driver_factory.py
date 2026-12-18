"""
Purpose: create the Chrome WebDriver in mobile-emulation mode (Factory pattern).

All browser start-up details live here - emulated device, language, autoplay,
headless flags - so fixtures simply call create_driver(settings).
"""
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

from config.devices import get_device
from config.settings import Settings
from utils.logger import get_logger

log = get_logger(__name__)


def build_chrome_options(settings: Settings) -> Options:
    device = get_device(settings.device)
    options = Options()
    options.add_experimental_option("mobileEmulation", device)
    # Force one UI language so text-based fallbacks behave the same on every machine.
    options.add_argument(f"--lang={settings.language}")
    options.add_experimental_option("prefs", {"intl.accept_languages": settings.language})
    # "eager": driver.get() returns once the HTML is parsed (DOMContentLoaded) instead of
    # waiting for every resource. Twitch streams video on the home page, so the full
    # "load" event can take minutes; the page objects wait explicitly for what they need.
    options.page_load_strategy = "eager"
    options.add_argument("--disable-notifications")
    options.add_argument("--autoplay-policy=no-user-gesture-required")
    options.add_argument("--mute-audio")
    if settings.headless:
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
    # Window big enough to show the emulated phone screen in full when running headed.
    metrics = device["deviceMetrics"]
    options.add_argument(f"--window-size={metrics['width'] + 40},{metrics['height'] + 160}")
    return options


def create_driver(settings: Settings) -> webdriver.Chrome:
    """Selenium Manager (Selenium >= 4.6) downloads the matching chromedriver automatically."""
    log.info("Starting Chrome | device=%s headless=%s lang=%s",
             settings.device, settings.headless, settings.language)
    driver = webdriver.Chrome(options=build_chrome_options(settings))
    driver.implicitly_wait(0)  # explicit waits only; implicit waits hide timing problems
    driver.set_page_load_timeout(settings.timeouts.page_load)
    return driver
