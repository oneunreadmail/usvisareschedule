import os
from dotenv import load_dotenv
from src.telegram_bot import send_message
from src.visa_checker import login_and_check_loop, attention_notify


def main() -> None:
    load_dotenv(override=False)

    def on_event(event: str, info: object = None) -> None:
        if event == "available":
            locale = os.getenv("AIS_LOCALE_PATH", "en-kz")
            link = f"https://ais.usvisa-info.com/{locale}/niv"
            print("[main] Availability detected; sending notification")
            send_message(f"AIS reschedule may be available now. Check: {link}")
            # Try to bring browser to front and play a sound; keep window open
            try:
                if info is not None:
                    attention_notify(info)  # info is Page
            except Exception as e:
                print(f"[main] Attention notify failed: {e}")
        elif event == "busy":
            print("[main] System busy detected.")
        elif event == "not_available":
            print("[main] No availability this cycle.")
        elif event == "login":
            print("[main] Performing login flow.")
        elif event == "error":
            print(f"[main] Error during check: {info}")

    # Run indefinitely; press Ctrl+C to stop.
    login_and_check_loop(on_event=on_event)


if __name__ == "__main__":
    main()
