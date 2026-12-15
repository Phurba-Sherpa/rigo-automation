import re
import sys
from datetime import datetime

from playwright.sync_api import Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from clock_page import new_clock_page, open_clock_page
from daily_login import SESSION_FILE

CONFIRMATION_TIMEOUT_MS = 15000


def check_out(page: Page) -> None:
    button = open_clock_page(page, "out")
    confirmed = (
        page.get_by_text(
            re.compile(r"^\s*(?:Clocked Out|Clock Out saved\.?)\s*$", re.IGNORECASE)
        )
        .and_(page.locator(":visible"))
        .first
    )
    submit = page.get_by_role(
        "button", name=re.compile(r"^(?:Submit|CheckOut Submit Button)$", re.IGNORECASE)
    )

    button.click()
    # RigoHR can record the checkout immediately or ask for a second click.
    try:
        confirmed.or_(submit).first.wait_for(timeout=CONFIRMATION_TIMEOUT_MS)
        if confirmed.is_visible():
            return
        if submit.is_visible():
            submit.click(timeout=10000)
        confirmed.wait_for(timeout=CONFIRMATION_TIMEOUT_MS)
    except PlaywrightTimeoutError as exc:
        if not confirmed.is_visible():
            raise RuntimeError(
                "Could not confirm checkout. Check RigoHR attendance before retrying."
            ) from exc


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = new_clock_page(browser)
        try:
            check_out(page)
            print(f"[{datetime.now()}] RigoHR confirmed checkout.", flush=True)
        except Exception as e:
            page.screenshot(path="debug_checkout_failure.png", full_page=True)
            print(f"[{datetime.now()}] Check-out failed: {e}", file=sys.stderr)
            raise SystemExit(1) from e
        else:
            try:
                page.context.storage_state(path=SESSION_FILE)
            except OSError as e:
                print(
                    f"[{datetime.now()}] Could not save session: {e}", file=sys.stderr
                )
        finally:
            browser.close()


if __name__ == "__main__":
    main()
