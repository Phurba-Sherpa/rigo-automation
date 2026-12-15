import json
import re
import sys
import time
from datetime import datetime

from playwright.sync_api import Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

LOGIN_URL = "https://app.rigohr.com/login"
APP_URL = re.compile(r"^https://app\.rigohr\.com/(?!login(?:[/?#]|$))")
SESSION_FILE = "session.json"
MAX_RETRIES = 3


def login(page: Page) -> None:
    """Sign in through Microsoft in the caller's browser context."""
    with open("credentials.json") as f:
        creds = json.load(f)

    microsoft = page.get_by_role("button", name="Continue with Microsoft", exact=True)
    network_error = page.get_by_text("Network error", exact=False)
    for attempt in range(1, MAX_RETRIES + 1):
        page.goto(LOGIN_URL)
        page.fill('input[name="login"]', creds["email"])
        page.get_by_role("button", name="Continue", exact=True).click()
        try:
            microsoft.or_(network_error).first.wait_for(timeout=15000)
        except PlaywrightTimeoutError as exc:
            page.screenshot(path="debug_after_email.png", full_page=True)
            raise RuntimeError("Microsoft sign-in button did not appear.") from exc

        if not network_error.is_visible():
            break
        print(
            f"[{datetime.now()}] Attempt {attempt}: network error after email submit."
        )
        if attempt == MAX_RETRIES:
            raise RuntimeError("Repeated network error after email submit.")
        time.sleep(10 * attempt)

    microsoft.click(timeout=15000)
    if APP_URL.match(page.url):
        return

    password = page.locator('#i0118:visible, input[name="passwd"]:visible').first
    try:
        password.wait_for(timeout=10000)
    except PlaywrightTimeoutError:
        # A trusted Microsoft session can return directly to RigoHR.
        pass
    else:
        if not page.url.startswith("https://login.microsoftonline.com/"):
            raise RuntimeError(
                "Unexpected sign-in host. Stopping before password entry."
            )
        password.fill(creds["password"])
        page.locator("#idSIButton9").click()

    if not APP_URL.match(page.url):
        # Microsoft reuses the Sign in button ID on the Stay signed in? prompt.
        yes = page.get_by_role("button", name="Yes", exact=True)
        try:
            yes.wait_for(timeout=8000)
        except PlaywrightTimeoutError:
            pass
        else:
            yes.click()

    try:
        page.wait_for_url(APP_URL, timeout=15000)
    except PlaywrightTimeoutError as exc:
        page.screenshot(path="debug_login.png", full_page=True)
        raise RuntimeError("Sign-in did not return to RigoHR.") from exc


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        try:
            login(context.new_page())
            context.storage_state(path=SESSION_FILE)
            print(f"[{datetime.now()}] Daily login successful. Session refreshed.")
        except Exception as e:
            print(f"[{datetime.now()}] Daily login failed: {e}", file=sys.stderr)
            raise SystemExit(1) from e
        finally:
            browser.close()


if __name__ == "__main__":
    main()
