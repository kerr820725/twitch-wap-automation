"""
Purpose: the phones that Chrome can emulate (screen size, pixel ratio, user agent).

Explicit metrics + user agent are used instead of Chrome's built-in device names,
because that built-in list changes between Chrome versions. Add a device by adding
one entry here and run `pytest --device <key>`; nothing else needs to change.
"""

DEVICES = {
    "pixel_7": {
        "deviceMetrics": {"width": 412, "height": 915, "pixelRatio": 2.625},
        "userAgent": (
            "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
        ),
    },
    "iphone_14": {
        "deviceMetrics": {"width": 390, "height": 844, "pixelRatio": 3.0},
        "userAgent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
        ),
    },
}


def get_device(name: str) -> dict:
    """Return the emulation settings for a device key, with a clear error for typos."""
    try:
        return DEVICES[name]
    except KeyError as exc:
        raise ValueError(f"Unknown device '{name}'. Available: {', '.join(DEVICES)}") from exc
