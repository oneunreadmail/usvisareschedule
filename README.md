US Visa Reschedule Checker (AIS) – Dockerized

Overview
- Headless checker that logs into `ais.usvisa-info.com`, navigates to your NIV account, attempts to open the reschedule flow, and detects the "system is busy. please try again later" message.
- If rescheduling appears possible (i.e., no busy message), it sends a Telegram message to you.
- Packaged in Docker with an hourly loop and a small random jitter.

Important Notes
- Use this responsibly. Automating logins may violate site terms. Proceed at your own risk.
- If the site introduces CAPTCHA/MFA, you’ll need to sign in manually once using a non-headless run to seed a persistent profile (mount the profile dir as a Docker volume). This project supports that via a `RUN_HEADFUL=true` env.
- Localization: Set `AIS_LOCALE_PATH` (e.g., `en-kz` for Kazakhstan English). The checker uses robust, text-first selectors but sites can change; you might need to tweak selectors.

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

