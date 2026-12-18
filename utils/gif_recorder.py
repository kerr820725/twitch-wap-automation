"""
Purpose: optional recording of a test run as an animated GIF (pytest --record-gif).

Pages call `snap(label)` after each meaningful step; when recording is on, each
call adds one captioned frame here, and the GIF is written when the test ends.
"""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw

from utils.logger import get_logger

log = get_logger(__name__)


class GifRecorder:
    """Collects one resized screenshot per step and writes them as a looping GIF."""

    def __init__(self, output: Path, frame_ms: int = 900, width: int = 360):
        self.output = output          # where the GIF is written
        self.frame_ms = frame_ms      # how long each frame is shown
        self.width = width            # frame width in pixels (height keeps the ratio)
        self.frames: list[Image.Image] = []

    def capture(self, driver, label: str) -> None:
        image = Image.open(io.BytesIO(driver.get_screenshot_as_png())).convert("RGB")
        height = int(image.height * self.width / image.width)
        image = image.resize((self.width, height))
        # Caption bar at the bottom: "<step number>. <label>"
        draw = ImageDraw.Draw(image)
        draw.rectangle([0, height - 26, self.width, height], fill=(0, 0, 0))
        draw.text((8, height - 20), f"{len(self.frames) + 1}. {label}", fill=(255, 255, 255))
        self.frames.append(image)

    def save(self) -> Path | None:
        if not self.frames:
            return None
        self.output.parent.mkdir(parents=True, exist_ok=True)
        # Hold the last frame (the result) three times longer than the others.
        durations = [self.frame_ms] * (len(self.frames) - 1) + [self.frame_ms * 3]
        self.frames[0].save(self.output, save_all=True, append_images=self.frames[1:],
                            duration=durations, loop=0)
        log.info("GIF saved: %s (%s frames)", self.output, len(self.frames))
        return self.output
