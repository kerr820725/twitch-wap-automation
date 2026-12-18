"""
Purpose: central run configuration - site URL, device, browser flags and timeouts.

Only values that change with the environment live here (a slow network or CI
machine needs longer timeouts). Fixed details of how a page behaves - e.g. how
long Twitch's player controls stay on screen - are named constants in the class
that uses them, next to the code they explain.

TIMEOUT_SCALE multiplies every timeout at once, e.g. on a slow machine:
    set TIMEOUT_SCALE=2   (Windows)   /   export TIMEOUT_SCALE=2
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = ROOT_DIR / "artifacts"

TIMEOUT_SCALE = float(os.getenv("TIMEOUT_SCALE", "1"))


@dataclass(frozen=True)
class Timeouts:
    """Hard limits in seconds: when one runs out, the step fails with a clear message.
    Frozen so a test cannot change them by accident."""
    page_load: float = 30 * TIMEOUT_SCALE      # driver.get(), document.readyState, video player
    element: float = 15 * TIMEOUT_SCALE        # a required element (search icon, box, results)
    video_attempt: float = 15 * TIMEOUT_SCALE  # each of the 3 video attempts: wait, tap player, reload


@dataclass(frozen=True)
class Settings:
    """Values for one test session. Env vars: BASE_URL, DEVICE, HEADLESS, BROWSER_LANG, RECORD_GIF."""
    base_url: str = os.getenv("BASE_URL", "https://m.twitch.tv")
    device: str = os.getenv("DEVICE", "pixel_7")
    headless: bool = os.getenv("HEADLESS", "false").lower() == "true"
    language: str = os.getenv("BROWSER_LANG", "en-US")
    record_gif: bool = os.getenv("RECORD_GIF", "false").lower() == "true"
    timeouts: Timeouts = field(default_factory=Timeouts)
