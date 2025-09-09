import os
import time
from dataclasses import dataclass
from typing import Optional

from playwright.sync_api import Page, expect, sync_playwright, TimeoutError as PlaywrightTimeoutError


@dataclass
class Config:
    locale_path: str
    email: str
    password: str
    headless: bool
    user_data_dir: str
    screenshots_dir: str

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            locale_path=os.getenv("AIS_LOCALE_PATH", "en-kz"),
            email=os.getenv("AIS_EMAIL", ""),
            password=os.getenv("AIS_PASSWORD", ""),
            headless=os.getenv("HEADLESS", "true").lower() == "true",
            user_data_dir=os.getenv("USER_DATA_DIR", "/data/profile"),
            screenshots_dir=os.getenv("SCREENSHOTS_DIR", "/screenshots"),
        )


class Locators:
    # Flexible text-based locators; adjust if site changes.
    COOKIE_ACCEPT = "button:has-text('Accept')"
    EMAIL = "input[name='user[email]']"
    PASSWORD = "input[name='user[password]']"
    SUBMIT = "button[type='submit'], input[type='submit']"
    CONTINUE_LINK = "a:has-text('Continue')"
    RESCHEDULE_LINK = "a:has-text('Reschedule'), a:has-text('Schedule')"
    BUSY_TEXT = "text=/system is busy\.? please try again later/i"
    DATEPICKER = ".ui-datepicker, [role='grid']"


def _screenshot(page: Page, cfg: Config, name: str) -> str:
    ts = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(cfg.screenshots_dir, f"{ts}-{name}.png")
    os.makedirs(cfg.screenshots_dir, exist_ok=True)
    try:
        page.screenshot(path=path, full_page=True)
        print(f"[screenshot] Saved {path}")
    except Exception as e:
        print(f"[screenshot] Failed to save screenshot: {e}")
    return path


def login_and_check() -> bool:
    """
    Returns True if rescheduling seems possible (no busy message detected).
    Returns False if busy message is found or on clear failure.
    """
    cfg = Config.from_env()
    if not cfg.email or not cfg.password:
        raise RuntimeError("AIS_EMAIL and AIS_PASSWORD must be set")

    base = f"https://ais.usvisa-info.com/{cfg.locale_path}/niv"
    sign_in_url = f"{base}/users/sign_in"

    print(f"[checker] Launching browser (headless={cfg.headless}) with profile {cfg.user_data_dir}")
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=cfg.user_data_dir,
            headless=cfg.headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
            viewport={"width": 1280, "height": 1200},
            locale="en-US",
        )
        page = context.new_page()
        try:
            page.goto(sign_in_url, wait_until="domcontentloaded", timeout=45000)
            # Accept cookies banner if shown
            try:
                page.locator(Locators.COOKIE_ACCEPT).first.click(timeout=3000)
                print("[checker] Accepted cookies banner")
            except PlaywrightTimeoutError:
                pass

            # If already logged in, AIS redirects away; otherwise fill form
            if page.url.endswith("/users/sign_in"):
                print("[checker] Filling sign-in form")
                page.fill(Locators.EMAIL, cfg.email)
                page.fill(Locators.PASSWORD, cfg.password)
                # Checkbox for terms if present
                try:
                    page.check("input[name='policy_confirmed']", timeout=2000)
                except PlaywrightTimeoutError:
                    pass
                page.locator(Locators.SUBMIT).first.click()
                # Wait to either navigate or see an error
                page.wait_for_load_state("domcontentloaded", timeout=45000)

            # Navigate to dashboard
            page.goto(base, wait_until="domcontentloaded", timeout=45000)
            _screenshot(page, cfg, "dashboard")

            # Click the first Continue link (account dashboard to case)
            try:
                page.locator(Locators.CONTINUE_LINK).first.click(timeout=10000)
                page.wait_for_load_state("domcontentloaded")
                print("[checker] Clicked Continue to enter case area")
            except PlaywrightTimeoutError:
                print("[checker] Could not find 'Continue' link; trying to proceed anyway")

            # Attempt to find and click Reschedule/Schedule
            clicked_reschedule = False
            try:
                res = page.locator(Locators.RESCHEDULE_LINK).first
                if res.is_visible(timeout=8000):
                    res.click()
                    page.wait_for_load_state("domcontentloaded")
                    clicked_reschedule = True
                    print("[checker] Entered reschedule/schedule flow")
            except Exception:
                pass

            # If not explicitly clicked, still check current view for busy message or datepicker
            # Wait briefly for either a busy message or a datepicker to appear
            busy_found = False
            try:
                page.locator(Locators.BUSY_TEXT).first.wait_for(state="visible", timeout=12000)
                busy_found = True
                print("[checker] Detected 'system is busy' message")
            except PlaywrightTimeoutError:
                pass

            if busy_found:
                _screenshot(page, cfg, "busy")
                return False

            # Look for datepicker/grid as a proxy for availability view loaded
            datepicker_visible = False
            try:
                page.locator(Locators.DATEPICKER).first.wait_for(state="visible", timeout=12000)
                datepicker_visible = True
            except PlaywrightTimeoutError:
                pass

            _screenshot(page, cfg, "post-check")
            if datepicker_visible or clicked_reschedule:
                print("[checker] Reschedule view appears accessible (no busy message)")
                return True

            # Fallback: if neither busy nor datepicker but no errors, assume not available
            print("[checker] Could not confirm reschedule view; treating as not available")
            return False
        except Exception as e:
            print(f"[checker] Error during check: {e}")
            _screenshot(page, cfg, "error")
            return False
        finally:
            try:
                context.close()
            except Exception:
                pass

