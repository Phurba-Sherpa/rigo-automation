# RigoHR Attendance Automation

Automatically logs in, clocks you **in** when your laptop boots, and clocks you **out** at 23:45 on weekdays — by driving a headless browser against RigoHR.

> ⚠️ This automates real "Clock In" / "Clock Out" actions on your behalf. Use responsibly — it reflects when your machine is on, not necessarily when you're actually working.
>
> ⚠️ **This stores your actual Microsoft/RigoHR password on disk** (`credentials.json`) so it can refresh its login session automatically. Treat this repo and folder as sensitive.

---

## Current scope

1. **Automatic login, check-in, and check-out** — check-in on boot, check-out on a weekday timer, no daily interaction needed.
2. **Manual trigger of any individual step** (login, check-in, or check-out) — for testing or one-off use outside the normal schedule.

---

## How it works

- RigoHR login goes through Microsoft SSO, so a real (headless) browser drives the login — not a simple API call.
- A **login** step runs first to get a fresh session, since RigoHR sessions are short-lived.
- Automatic and manual attendance run on any network with access to RigoHR and Microsoft sign-in, including home Wi-Fi.
- **Check-in and check-out** open the requested clock page using the saved session. If RigoHR asks for sign-in, both scripts call the same Microsoft login flow as `daily_login.py` and reopen the page once. If sign-in is still required, they stop before clicking a clock button.
- On **boot**, check-in runs after login succeeds.
- At **23:45 Monday–Friday** (Nepal time), a systemd timer runs check-out. If the laptop is off or asleep then, that day's check-out is skipped, not run later.

---

## 1. Setup

1. Clone this repo and install dependencies:
   ```bash
   git clone <this-repo-url> rigo-automation
   cd rigo-automation
   uv sync
   uv run playwright install chromium
   sudo .venv/bin/playwright install-deps chromium
   ```
2. Set up your credentials:
   ```bash
   cp credentials.example.json credentials.json
   chmod 600 credentials.json
   ```
   Edit `credentials.json` and fill in your real email and password.
3. Verify `credentials.json` and `session.json` are excluded from git (already handled by `.gitignore`, but double-check with `git status` before pushing anything).

---

## 2. Enable automatic login, check-in, and check-out

Three `systemd` services and one timer handle this:

| Service | Trigger | Depends on |
|---|---|---|
| `attendance-login` | On boot | — |
| `attendance-checkin` | On boot | Only runs if `attendance-login` succeeds |
| `attendance-checkout` | Mon–Fri 23:45 via `attendance-checkout.timer` | Refreshes its own session if needed |

Setup steps:
1. Copy the three `.service` files and `attendance-checkout.timer` from this repo into `/etc/systemd/system/`, updating the username and path inside each to match your machine.
2. Reload and enable:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable attendance-login.service
   sudo systemctl enable attendance-checkin.service
   sudo systemctl enable --now attendance-checkout.timer
   ```
3. Reboot once to confirm login + check-in fire correctly, and run `systemctl list-timers attendance-checkout.timer` to confirm the next check-out is the next weekday at 23:45.

Once enabled, no daily interaction is needed — everything runs automatically on boot and on the weekday timer.

---

## 3. Running things manually

Useful for testing, or if you ever need to trigger something outside the normal boot/shutdown flow:

```bash
uv run python daily_login.py     # refresh the login session
uv run python checkin.py         # clock in
uv run python checkout.py        # clock out
```

You can run either attendance script directly, even if `session.json` is missing. Run `daily_login.py` on its own to refresh the session without recording attendance.

Logs for each are written to `login.log`, `checkin.log`, and `checkout.log` in this folder — check these first if something doesn't seem to have registered on RigoHR.

---

## Security

- `credentials.json` and `session.json` hold real login secrets — never commit them, never share them, never copy them off this machine.
- `chmod 600 credentials.json` restricts it to your user only — this is already set up as part of the setup steps above.
- Each person running this needs their **own** `credentials.json` and `session.json`, tied to their own account.
- Storing a real password on disk is a real security trade-off — if this laptop is ever compromised, this file is a direct credential leak. Weigh that against the convenience for your own situation.
- Avoid running the login step repeatedly in quick succession while testing — enterprise Microsoft accounts can flag rapid automated sign-ins as suspicious.

---

## Planned improvements (not yet implemented)

- **Time-of-day guard** — skip the irrelevant action so a mid-day reboot doesn't accidentally trigger check-in or check-out.

---

## Found a bug?

If check-in/check-out fails, doesn't register on RigoHR, or you hit anything unexpected, please open an issue in this repo (or reach out directly) with:
- Which step failed (login / check-in / check-out)
- The relevant log file contents (`login.log` / `checkin.log` / `checkout.log`)
- Roughly what time it happened

That makes it much faster to track down than a "it didn't work" report alone.
