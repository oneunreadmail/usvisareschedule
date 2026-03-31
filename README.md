US Visa Reschedule Checker (AIS) – Dockerized

Overview
- Headless checker that logs into `ais.usvisa-info.com`, navigates to your NIV account, attempts to open the reschedule flow, and detects the "system is busy. please try again later" message.
- If rescheduling appears possible (i.e., no busy message), it sends a Telegram message to you.
- Packaged in Docker with an hourly loop and a small random jitter.

Important Notes
- Use this responsibly. Automating logins may violate site terms. Proceed at your own risk.
- If the site introduces CAPTCHA/MFA, you’ll need to sign in manually once using a non-headless run to seed a persistent profile (mount the profile dir as a Docker volume). This project supports that via a `RUN_HEADFUL=true` env.
- Localization: Set `AIS_LOCALE_PATH` (e.g., `en-kz` for Kazakhstan English). The checker uses robust, text-first selectors but sites can change; you might need to tweak selectors.

Debugging / Running With UI
- In Docker you won’t “see” a UI unless you add VNC/noVNC. The image uses Xvfb when `HEADLESS=false`, which creates a virtual display (not visible).
- Easiest way to debug interactively: run locally on your host with a visible browser and Playwright Inspector, then switch back to Docker.

Local (host) debug steps (recommended):
1) Create venv and install deps:
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   playwright install chromium
2) Set env and run headful with Inspector:
   export AIS_EMAIL=... AIS_PASSWORD=... AIS_LOCALE_PATH=en-kz
   export HEADLESS=false PWDEBUG=1 SLOW_MO_MS=200 DEVTOOLS=true ENABLE_TRACE=true DEBUG_PAUSE=false
   python -m src.checker
   - A browser window opens; Inspector lets you step, hover, and see selectors.
3) After you confirm the flow works, run in Docker headless for scheduling.

Docker trace-only debugging (no visible UI):
- Set `ENABLE_TRACE=true` in `.env` and run once. A trace is saved under `./screenshots/*-trace.zip`.
- View it on your host:
   - If you have Node Playwright: `npx playwright show-trace screenshots/<trace.zip>`
   - Or from the image: `docker run --rm -v $(pwd)/screenshots:/screenshots usvisa-checker playwright show-trace /screenshots/<trace.zip>`

Environment Variables (.env)
- AIS_LOCALE_PATH: Locale path, e.g., `en-kz` (default: `en-kz`).
- AIS_EMAIL: Your AIS account email.
- AIS_PASSWORD: Your AIS account password.
- TELEGRAM_BOT_TOKEN: Bot token, from BotFather.
- TELEGRAM_CHAT_ID: Your chat or channel ID to receive messages.
- HEADLESS: `true` or `false` (default: `true`).
- USER_DATA_DIR: Persistent profile dir inside container (default: `/data/profile`). Mount as a volume for persistence.
- SLEEP_SECONDS: Base sleep delay between checks (default: `3600`).
- JITTER_SECONDS: Random jitter added/subtracted (default: `300`).
- RUN_ONCE: If `true`, run a single check and exit (default: `false`).

Build and Run
1) Create an `.env` from the example and fill values:
   cp .env.example .env

2) Build the image:
   docker build -t usvisa-checker .

3) Run with a persistent volume for the browser profile and screenshots:
   docker run -d \
     --name usvisa-checker \
     --env-file .env \
     -v $(pwd)/data:/data \
     -v $(pwd)/screenshots:/screenshots \
     --restart unless-stopped \
     usvisa-checker

The container loops hourly by default with small jitter. To run once:
   docker run --rm --env-file .env -v $(pwd)/data:/data -v $(pwd)/screenshots:/screenshots usvisa-checker sh -lc 'RUN_ONCE=true /app/entrypoint.sh'

Non-headless one-time bootstrap (if needed)
- If login starts requiring CAPTCHA/MFA, do a one-time interactive login to seed cookies:
   docker run --rm -it \
     --env-file .env \
     -e HEADLESS=false \
     -v $(pwd)/data:/data \
     -v $(pwd)/screenshots:/screenshots \
     --ipc=host \
     --device /dev/dri \
     usvisa-checker

Notes on Detection
- The checker treats the presence of the text "system is busy. please try again later" (case-insensitive) as NOT reschedulable.
- If it reaches the reschedule/schedule view without that message, it sends a Telegram alert.
- It saves screenshots for debugging under `/screenshots`.

docker-compose (optional)
version: '3.8'
services:
  usvisa-checker:
    build: .
    env_file: .env
    volumes:
      - ./data:/data
      - ./screenshots:/screenshots
    restart: unless-stopped

Troubleshooting
- If the site structure changes, adjust the locator strategy in `src/visa_checker.py` (look for TODOs and the `Locators` class).
- Make sure your locale path is correct (e.g., `en-kz`, `ru-kz`).
- Confirm your Telegram bot can message your chat: send a message to the bot or add it to a group and use that chat ID.

macOS Scheduling (launchd)
- Use `scripts/run_check.sh` to run locally; it activates your venv, loads `.env`, applies optional jitter, and prevents sleep while running.
- Create logs directory: `mkdir -p logs`
- Copy and edit the template: `cp launchd/com.usvisa.checker.plist.example ~/Library/LaunchAgents/com.usvisa.checker.plist`
  - Replace `/Users/your-username/path/to/usvisareschedule` with your actual repo path.
  - If you want headless for reliability, set `HEADLESS=true` in `.env`. For manual debugging, run the script directly with `HEADLESS=false PWDEBUG=1` instead of scheduling it.
- Load and start:
  - `launchctl load -w ~/Library/LaunchAgents/com.usvisa.checker.plist`
  - Or on newer macOS: `launchctl bootstrap gui/$UID ~/Library/LaunchAgents/com.usvisa.checker.plist`
- Check status:
  - `launchctl list | grep com.usvisa.checker`
  - `tail -f logs/usvisa-checker.out.log logs/usvisa-checker.err.log`
- Unload:
  - `launchctl unload -w ~/Library/LaunchAgents/com.usvisa.checker.plist`

Notes
- Lid closed / sleep: macOS won’t run your LaunchAgent while the Mac is asleep. The script uses `caffeinate -s` to keep the system awake during the job, but it does not wake a sleeping Mac. With lid closed, the Mac typically sleeps; to keep it awake you need external power + external display (clamshell) or a persistent `caffeinate` session you start yourself.
- Screen locked: The job still runs when the screen is locked. Headful Chromium will render offscreen; you won’t see the window, which is fine for automation. For maximum reliability in scheduled runs, consider `HEADLESS=true` and reserve `HEADLESS=false + PWDEBUG=1` for manual debugging.
- Missed runs / backlog: launchd does not “backfill” missed intervals. If the Mac was asleep for 5 hours, it will run once after wake at the next opportunity; it will not run 10 times to catch up.
