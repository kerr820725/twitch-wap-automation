# Twitch WAP Automation

UI test framework for the Twitch mobile web site (WAP), built with
**Python + Selenium + pytest** and run in **Chrome mobile emulation**.

![Test run](docs/starcraft_ii.gif)

## Scenario and checks

| Step | Action | Checked by the test |
| --- | --- | --- |
| 1 | Go to Twitch (`https://m.twitch.tv`) | Host is `m.twitch.tv` and the mobile (WAP) layout is served, not the desktop site |
| 2 | Click the search icon | The search box is shown |
| 3 | Input `StarCraft II` | The `StarCraft II` category is suggested and its page opens |
| 4 | Scroll down 2 times | The list of live channels actually scrolled down |
| 5 | Select one streamer | The selected streamer's channel page opens |
| 6 | Wait until everything is loaded and take a screenshot | Video is playing (its time moves forward), no pop-up left on screen, screenshot saved |

Pop-ups that may appear before the video starts (mature-content gate, consent banner,
"Open in App" sheet) are closed automatically.

## Quick start

Requirements: Python 3.9+ (tested on 3.12) and Google Chrome. The matching
chromedriver is downloaded automatically by Selenium Manager.

Run every command from the project root (the folder that contains `pytest.ini`).

```bash
# 1. Create and activate a virtual environment (once)
python --version                  # must be 3.9 or newer (use python3 on macOS / Linux)
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux

# 2. Install dependencies (once)
python -m pip install -r requirements.txt

# 3. Run (python -m pytest always uses the venv's Python, never another one on PATH)
python -m pytest                    # all enabled browser cases (unit tests excluded)
python -m pytest -k starcraft_ii    # one case, by its id
python -m pytest -m smoke           # only cases tagged "smoke"
python -m pytest -m unit --html=artifacts/unit_report.html  # framework unit tests only (no browser, < 1 s)
python -m pytest --device iphone_14 # another emulated device
python -m pytest --headless         # no browser window (CI)
python -m pytest --record-gif       # also writes docs/<case id>.gif
```

### Command-line options

| Option | Env variable | Default | Purpose |
| --- | --- | --- | --- |
| `--device` | `DEVICE` | `pixel_7` | Emulated device, a key in `config/devices.py` |
| `--headless` | `HEADLESS` | off | Run Chrome without a window |
| `--base-url` | `BASE_URL` | `https://m.twitch.tv` | Site under test |
| `--record-gif` | `RECORD_GIF` | off | Save a GIF per case to `docs/<case id>.gif` |
| — | `BROWSER_LANG` | `en-US` | Browser UI language |

### Timeouts

Timeouts that depend on the environment live in `config/settings.py`. On a slow network or
CI machine, scale them all at once: `set TIMEOUT_SCALE=2` (Windows) / `export TIMEOUT_SCALE=2`.

| Setting | Default (s) | Used for | When it runs out |
| --- | --- | --- | --- |
| `page_load` | 30 | Loading a page, video player appearing | Test fails: "Page did not load within 30s" |
| `element` | 15 | Required elements (search icon, search box, suggestion, live channels) | Test fails, naming the element and the wait |
| `video_attempt` | 15 | Each of 3 attempts for the video: wait, tap player, reload | After all 3: `StreamNotPlayableError` |

Fixed details of how a page behaves are named constants in the class that uses them,
e.g. `StreamerPage.CONTROLS_FADE_SECONDS` (player controls hide after ~4 s) or
`BasePage.SCROLL_SETTLE_SECONDS` (pause after a scroll).

### Outputs

| Path | Content |
| --- | --- |
| `artifacts/<time>_<case id>_<channel>.png` | Screenshot from step 6 |
| `artifacts/report.html` | HTML test report, with a screenshot of the final screen embedded in each browser test |
| `artifacts/FAILED_<test>.png` | Screenshot taken when a test fails |
| `docs/<case id>.gif` | Step-by-step GIF (only with `--record-gif`) |

## Adding a test case

Cases are data, not code. Add an entry to `data/search_cases.yaml`:

```yaml
- id: fortnite          # unique; becomes the pytest id
  query: Fortnite       # typed into the search box; must be a category name
  scrolls: 2            # scroll-down steps on the category page
  tags: [smoke]         # optional pytest markers
  enabled: true         # false = skip without deleting
```

The file is checked before any browser starts: unknown fields, missing values,
negative `scrolls` or duplicate ids fail immediately with a clear message.

## Project structure

```
twitch-wap-automation/
├── config/
│   ├── settings.py          # base URL, timeouts, flags (env-var overridable)
│   └── devices.py           # emulated phones (screen size + user agent)
├── core/
│   ├── driver_factory.py    # Chrome in mobile-emulation mode
│   ├── base_page.py         # parent of all pages: waits, safe click, scroll, screenshots
│   └── exceptions.py        # named errors raised by pages
├── components/
│   └── popups.py            # optional pop-ups and the recursive handler that closes them
├── pages/                   # Page Objects, one class per screen
│   ├── home_page.py
│   ├── search_page.py       # search box + suggestion list
│   ├── category_page.py     # live channels of one category
│   └── streamer_page.py
├── data/
│   └── search_cases.yaml    # test cases (one entry = one run)
├── tests/
│   ├── test_search_streamer.py   # the scenario: 6 steps + a check after each
│   └── unit/test_framework.py    # framework logic, no browser
├── utils/
│   ├── data_loader.py       # reads and validates the YAML cases
│   ├── gif_recorder.py      # per-step frames -> docs/<case id>.gif
│   ├── steps.py             # names each test step; a failure says which step broke
│   └── logger.py
├── conftest.py              # fixtures, CLI options, screenshot on failure
├── pytest.ini
└── requirements.txt
```

## Design decisions

- **Page Object Model.** Each screen is a class; navigation methods return the next page
  (`tap_search_icon()` → `SearchPage`), so the test reads like the user journey. Locators and waits
  live in page classes, so a Twitch markup change is fixed in one place.
- **Data-driven cases.** The test is written once and parametrized from YAML; a new case is a
  data change, not a code change.
- **Pages act, tests assert.** Pages raise named exceptions; every pass/fail decision is in the test,
  with a readable message per step.
- **Explicit waits only.** "Fully loaded" = document ready, correct channel URL, player visible, and
  `<video>` with `readyState >= 3` and real frames; then, right before the screenshot, the video's
  `currentTime` must move forward. A live stream can rebuffer for a moment, so "playing" is judged
  over a few seconds, not from one reading. Every wait fails with a message naming what it
  waited for and for how long.
- **The report reads step by step.** Each step runs in `with step(...)`. `report.html` shows a
  Steps table per test (result and time of each step, green/red, with a one-line reason on the
  step that failed, e.g. *TimeoutException: Search box was on screen but did not accept typing
  after 15s*), then the screenshot of the final screen, then a short (`--tb=short`) trace.
- **Search through the suggestion list.** For a signed-out, automated browser Twitch's full results
  page (`/search?term=...`) answers "Please try a different keyword" for every query (checked with
  StarCraft II and Minecraft), while the suggestion list under the search box works. The test types
  the query and opens the matching category from the suggestions - which is also how a user finds
  live StarCraft II streams - then scrolls its live channels.
- **Recover like a user, but never silently.** If the player stays black, the page taps the player, then reloads, before failing. Any recovery that was needed is
  shown as a warning in the terminal and as a warning box in `report.html`, so an unstable
  environment is visible instead of hidden behind a green result.
- **Recursive pop-up handling** with a depth limit: closing one pop-up can reveal another (e.g. a
  consent banner over the mature-content gate), so the handler calls itself again after each close.
  It also runs inside the video wait and whenever a click is intercepted. A new pop-up is one entry in
  `KNOWN_POPUPS`.
- **Fallback locators** for fragile elements, preferring `data-a-target` and structure over text; the
  browser language is pinned to `en-US` so text fallbacks are stable.
- **Fast framework unit tests** for data validation, pop-up recursion and channel matching.

## Extending

| To add | Change |
| --- | --- |
| A test case | One entry in `data/search_cases.yaml` |
| A device | An entry in `config/devices.py` |
| A pop-up | A `Popup(name, locators)` in `components/popups.py` |
| A new page | A class under `pages/` that extends `BasePage` |
| A new journey | A new test file under `tests/` (and a data file if it is data-driven) |

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `SessionNotCreatedException` about the Chrome version | An old chromedriver on `PATH` is used instead of Selenium Manager's. Remove it from `PATH` or update Chrome. |
| "Desktop site was served" | Check `--device`. |
| `TimeoutException` on the search icon or a card | Twitch changed its markup. Update the locator list in the page class; see the failure screenshot in `artifacts/`. |
| `StreamNotPlayableError` | Slow network or a new overlay. Set `TIMEOUT_SCALE=2`, or add the overlay to `KNOWN_POPUPS`. |
| Warning "the video needed recovery steps" | The test passed, but the player only started after a tap or reload. Usually a slow or unstable network. |
| `ValueError` before any browser starts | A mistake in `data/search_cases.yaml`; the message names the case and field. |
