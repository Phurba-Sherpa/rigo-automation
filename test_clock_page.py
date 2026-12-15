"""Exercise session handling in Chromium with all requests intercepted locally."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from checkout import check_out
from clock_page import CLOCK_URL, new_clock_page, open_clock_page
from daily_login import LOGIN_URL, SESSION_FILE

SIGN_IN = """
<input name="login">
<button onclick="this.hidden=true; ms.hidden=false">Continue</button>
<button id="ms" hidden onclick="location.href='https://login.microsoftonline.com/auth'">
    Continue with Microsoft
</button>
"""
PASSWORD = """
<input id="i0118" type="password">
<button id="idSIButton9" onclick="
    if (document.querySelector('input').value === 'test-password') {
        this.disabled=true;
        setTimeout(() => location.href='/stay', 100);
    }
">Sign in</button>
"""
STAY = """
<button id="idSIButton9" onclick="location.href='https://app.rigohr.com/home'">Yes</button>
"""


class ClockPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(
            args=["--host-resolver-rules=MAP * ~NOTFOUND"]
        )
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.authorized = False
        self.reject_session = False
        self.sign_ins = 0
        self.network_error = False
        self.clock_html = None

    def page(self):
        page = new_clock_page(self.browser)
        self.addCleanup(page.context.close)
        page.context.route("**/*", self.respond)
        return page

    def respond(self, route):
        url = route.request.url
        if url.startswith(CLOCK_URL):
            if self.authorized and not self.reject_session:
                action = url.split("/")[-1].title()
                html = self.clock_html or f"<button>Clock {action}</button>"
            elif url.endswith("/out"):
                html = f'<script>location.replace("{LOGIN_URL}")</script>'
            else:
                # RigoHR can show the login form without changing the clock URL.
                html = SIGN_IN
        elif url == LOGIN_URL:
            html = SIGN_IN
            if self.network_error:
                self.network_error = False
                html = html.replace(
                    "ms.hidden=false", "document.body.innerText='Network error'"
                )
        elif url == "https://login.microsoftonline.com/auth":
            self.sign_ins += 1
            html = PASSWORD
        elif url == "https://login.microsoftonline.com/stay":
            html = STAY
        elif url == "https://app.rigohr.com/home":
            self.authorized = True
            html = "<script>localStorage.setItem('session', 'refreshed')</script>"
        else:
            route.abort()
            return
        route.fulfill(content_type="text/html", body=html)

    def credentials(self):
        Path("credentials.json").write_text(
            json.dumps({"email": "test@example.com", "password": "test-password"})
        )

    def test_valid_session_needs_no_credentials(self):
        self.authorized = True
        Path(SESSION_FILE).write_text('{"cookies": [], "origins": []}')
        button = open_clock_page(self.page(), "in")
        self.assertEqual(button.inner_text(), "Clock In")
        self.assertEqual(self.sign_ins, 0)

    def test_missing_session_checkin(self):
        self.credentials()
        button = open_clock_page(self.page(), "in")
        self.assertEqual(button.inner_text(), "Clock In")
        self.assertEqual(self.sign_ins, 1)
        restored = self.page()
        restored.goto(CLOCK_URL + "in")
        self.assertEqual(
            restored.evaluate("localStorage.getItem('session')"), "refreshed"
        )

    def test_transient_network_error_reuses_daily_login_retry(self):
        self.credentials()
        self.network_error = True
        with patch("daily_login.time.sleep") as sleep:
            button = open_clock_page(self.page(), "in")
        sleep.assert_called_once_with(10)
        self.assertEqual(button.inner_text(), "Clock In")
        self.assertEqual(self.sign_ins, 1)

    def test_expired_session_checkout(self):
        self.credentials()
        Path(SESSION_FILE).write_text('{"cookies": [], "origins": []}')
        button = open_clock_page(self.page(), "out")
        self.assertEqual(button.inner_text(), "Clock Out")
        self.assertEqual(self.sign_ins, 1)

    def test_login_redirect_after_refresh_stops_without_saving(self):
        self.credentials()
        self.reject_session = True
        with self.assertRaisesRegex(RuntimeError, "still requires login"):
            open_clock_page(self.page(), "out")
        self.assertEqual(self.sign_ins, 1)
        self.assertFalse(Path(SESSION_FILE).exists())

    def test_direct_checkout_does_not_click_submit_again(self):
        self.authorized = True
        self.clock_html = """
        <button onclick="this.hidden=true; result.hidden=false">Clock Out</button>
        <section id="result" hidden>
            <p>Clocked Out</p><p>Thank you. Your attendance has been recorded.</p>
            <button onclick="window.extraClick=true">Done</button>
            <button onclick="window.extraClick=true">Submit</button>
        </section>
        """
        page = self.page()
        check_out(page)
        self.assertIsNone(page.evaluate("window.extraClick"))

    def test_checkout_with_submit_and_success_toast(self):
        self.authorized = True
        self.clock_html = """
        <button onclick="this.hidden=true; confirmButton.hidden=false">Clock Out</button>
        <button id="confirmButton" hidden onclick="
            window.submits = (window.submits || 0) + 1;
            setTimeout(() => toast.hidden=false, 100);
        ">Submit</button>
        <p id="toast" hidden>Clock Out saved.</p>
        """
        page = self.page()
        check_out(page)
        self.assertEqual(page.evaluate("window.submits"), 1)
        self.assertTrue(page.locator("#toast").is_visible())

    def test_missing_confirmation_does_not_retry_checkout(self):
        self.authorized = True
        self.clock_html = """
        <button onclick="window.clicks = (window.clicks || 0) + 1">Clock Out</button>
        <p>Clocked In</p>
        """
        page = self.page()
        with (
            patch("checkout.CONFIRMATION_TIMEOUT_MS", 300),
            self.assertRaisesRegex(RuntimeError, "Could not confirm checkout"),
        ):
            check_out(page)
        self.assertEqual(page.evaluate("window.clicks"), 1)


if __name__ == "__main__":
    unittest.main()
