import os
from dotenv import load_dotenv
from telegram_bot import send_message
from visa_checker import login_and_check


def main() -> None:
    load_dotenv(override=False)
    ok = login_and_check()
    if ok:
        locale = os.getenv("AIS_LOCALE_PATH", "en-kz")
        link = f"https://ais.usvisa-info.com/{locale}/niv"
        send_message(f"AIS reschedule may be available now. Check: {link}")
    else:
        print("[main] No reschedule availability detected (or system busy).")
        send_message(f"No reschedule availability detected")


if __name__ == "__main__":
    main()
