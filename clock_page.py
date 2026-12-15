from datetime import datetime
from pathlib import Path
from typing import Literal

from playwright.sync_api import Browser, Locator, Page

from daily_login import SESSION_FILE, login

CLOCK_URL = "https://app.rigohr.com/hr/clock/"


def new_clock_page(browser: Browser) -> Page:
    state = SESSION_FILE if Path(SESSION_FILE).is_file() else None
    return browser.new_context(storage_state=state).new_page()


def open_clock_page(page: Page, direction: Literal["in", "out"]) -> Locator:
    """Refresh an expired session once, before any attendance action."""
    url = CLOCK_URL + direction
    button = page.get_by_role("button").filter(has_text=f"Clock {direction.title()}")
    sign_in = page.locator(
        'input[name="login"]:visible, #i0116:visible, #i0118:visible'
    ).first

    def load_clock_page() -> bool:
        page.goto(url)
        button.or_(sign_in).first.wait_for(timeout=30000)
        return button.is_visible()

    if not load_clock_page():
        print(f"[{datetime.now()}] Signing in before check-{direction}...")
        login(page)
        if not load_clock_page():
            raise RuntimeError("RigoHR still requires login after session refresh.")
        page.context.storage_state(path=SESSION_FILE)

    return button
