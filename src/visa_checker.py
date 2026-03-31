import os
import time
from dataclasses import dataclass
from typing import Optional, Callable
import random
import sys
import subprocess

from playwright.sync_api import Page, expect, sync_playwright, TimeoutError as PlaywrightTimeoutError


@dataclass
class Config:
    locale_path: str
    email: str
    password: str
    headless: bool
    user_data_dir: str
    screenshots_dir: str
    slow_mo_ms: int
    enable_trace: bool
    debug_pause: bool
    devtools: bool

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            locale_path=os.getenv("AIS_LOCALE_PATH", "en-kz"),
            email=os.getenv("AIS_EMAIL", ""),
            password=os.getenv("AIS_PASSWORD", ""),
            headless=os.getenv("HEADLESS", "true").lower() == "true",
            user_data_dir=os.getenv("USER_DATA_DIR", "/data/profile"),
            screenshots_dir=os.getenv("SCREENSHOTS_DIR", "/screenshots"),
            slow_mo_ms=int(os.getenv("SLOW_MO_MS", "0") or 0),
            enable_trace=os.getenv("ENABLE_TRACE", "false").lower() == "true",
            debug_pause=os.getenv("DEBUG_PAUSE", "false").lower() == "true",
            devtools=os.getenv("DEVTOOLS", "false").lower() == "true",
        )


class Locators:
    # Flexible text-based locators; adjust if site changes.
    COOKIE_ACCEPT = "button:has-text('Accept')"
    EMAIL = "input[name='user[email]']"
    PASSWORD = "input[name='user[password]']"
    SUBMIT = "button[type='submit'], input[type='submit']"
    CONTINUE_LINK = "a:has-text('Continue')"
    RESCHEDULE_LINK = "a:has-text('Reschedule'), a:has-text('Schedule')"
    BUSY_TEXT = "text=/System is busy/i"  # legacy fallback, prefer BUSY_ID
    BUSY_ID = "#consulate_date_time_not_available"
    APPOINTMENT_DATE_TEXT = "text=/Date of Appointment/i"
    DATEPICKER = ".ui-datepicker, [role='grid']"
    SIGN_IN_HEADER = "h1:has-text('Sign in'), h2:has-text('Sign in')"
    FACILITY_SELECT = "#appointments_consulate_appointment_facility_id"
    LOGIN_REQUIRED_TEXT = "text=You need to sign in or sign up before continuing."
    SIGNIN_OR_CREATE = "text=/Sign in or Create an Account/i"
    PAGE_NOT_FOUND_TEXT = "text=Page Not Found/i"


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


def _accept_cookies_if_present(page: Page) -> None:
    try:
        page.locator(Locators.COOKIE_ACCEPT).first.click(timeout=2000)
        print("[checker] Accepted cookies banner")
    except PlaywrightTimeoutError:
        pass


def _is_on_signin(page: Page) -> bool:
    try:
        if page.url.endswith("/users/sign_in"):
            return True
        # quick probe for login form
        if page.locator(Locators.EMAIL).is_visible(timeout=500):
            return True
        # explicit header variants sometimes shown
        if page.locator(Locators.SIGN_IN_HEADER).first.is_visible(timeout=300):
            return True
        if page.locator(Locators.SIGNIN_OR_CREATE).first.is_visible(timeout=300):
            return True
        return False
    except PlaywrightTimeoutError:
        return False
    except Exception:
        return False


def _perform_login(page: Page, cfg: Config) -> None:
    print("[checker] Filling sign-in form")
    page.fill(Locators.EMAIL, cfg.email)
    page.fill(Locators.PASSWORD, cfg.password)
    try:
        page.locator("label").filter(has_text="I have read and understood").locator("div").click()
    except PlaywrightTimeoutError:
        pass
    page.get_by_role("button", name="Sign In").click()
    page.wait_for_load_state("domcontentloaded", timeout=45000)
    if cfg.debug_pause:
        print("[checker] DEBUG_PAUSE enabled; pausing after login submit")
        page.pause()


def _handle_login_prompts(page: Page) -> None:
    """Handle login-required popups and land on the login form if needed."""
    try:
        # If the explicit gate text is present, dismiss modal/alert if any
        if page.locator(Locators.LOGIN_REQUIRED_TEXT).first.is_visible(timeout=500):
            print("[checker] Login gate detected; attempting to dismiss and proceed to sign-in")
            # Common OK/Close buttons
            for btn_sel in (
                "button:has-text('OK')",
                "button:has-text('Ok')",
                "button:has-text('Close')",
                "[role=button]:has-text('OK')",
            ):
                try:
                    page.locator(btn_sel).first.click(timeout=800)
                    break
                except PlaywrightTimeoutError:
                    continue
                except Exception:
                    continue
            # Wait briefly for redirect or login form
            try:
                page.wait_for_url("**/users/sign_in", timeout=4000)
            except Exception:
                pass
            try:
                page.locator(Locators.EMAIL).first.wait_for(state="visible", timeout=2000)
            except Exception:
                pass
        # If we see the sign-in/create header, we are on login page
        elif page.locator(Locators.SIGNIN_OR_CREATE).first.is_visible(timeout=500):
            print("[checker] Sign in or Create an Account detected; preparing to login")
    except PlaywrightTimeoutError:
        pass
    except Exception:
        pass


def _enter_case_area(page: Page) -> None:
    try:
        page.locator(Locators.CONTINUE_LINK).first.click(timeout=8000)
        page.wait_for_load_state("domcontentloaded")
        print("[checker] Clicked Continue to enter case area")
    except PlaywrightTimeoutError:
        pass


def _open_reschedule_flow(page: Page) -> bool:
    # If we already see the availability view or busy banner, nothing to open
    try:
        if page.locator(Locators.DATEPICKER).first.is_visible(timeout=800):
            return True
    except Exception:
        pass
    try:
        if page.locator(Locators.BUSY_ID).first.is_visible(timeout=800):
            return True
    except Exception:
        pass

    # Try tabs first (names vary)
    try:
        try:
            res = page.get_by_role("tab", name="Reschedule Appointment")
            res.wait_for(state="visible", timeout=3000)
        except PlaywrightTimeoutError:
            res = page.get_by_role("tab", name="Schedule Appointment")
        res.wait_for(state="visible", timeout=5000)
        res.click()
        page.wait_for_load_state("domcontentloaded")
        print("[checker] Opened schedule/reschedule tab")
    except PlaywrightTimeoutError:
        # Some layouts might show only a link
        try:
            page.locator(Locators.RESCHEDULE_LINK).first.click(timeout=4000)
        except PlaywrightTimeoutError:
            # Fallback: any anchor that looks like a schedule link
            try:
                page.locator("a[href*='schedule']").first.click(timeout=3000)
            except PlaywrightTimeoutError:
                return False

    # Walk through the reschedule flow steps (links/buttons)
    try:
        try:
            page.get_by_role("link", name="Reschedule Appointment").click(timeout=2500)
        except PlaywrightTimeoutError:
            page.get_by_role("link", name="Schedule Appointment").click(timeout=2500)
    except PlaywrightTimeoutError:
        pass

    # Some flows have a list/radio to choose case
    try:
        page.locator("form div").nth(2).click(timeout=2500)
    except PlaywrightTimeoutError:
        pass

    # Click continue 2x best-effort
    for _ in range(2):
        try:
            page.get_by_role("button", name="Continue").click(timeout=3000)
            page.wait_for_load_state("domcontentloaded")
        except PlaywrightTimeoutError:
            break

    return True


def _check_busy_in_context(ctx) -> bool:
    """Check a page or frame for the busy banner by id and/or text.
    Uses computed style to detect visibility and also matches busy text.
    """
    # JS-based probe handles cases like class "display-none" but inline style display:block
    try:
        res = ctx.evaluate(
            """
            () => {
              const el = document.getElementById('consulate_date_time_not_available');
              if (el) {
                const s = getComputedStyle(el);
                const visible = (s.display !== 'none' && s.visibility !== 'hidden') || el.style.display === 'block';
                const txt = (el.textContent || '').toLowerCase();
                if (visible || txt.includes('system is busy') || txt.includes('try again later')) {
                  return true;
                }
              }
              // Fallback: scan text nodes in the document for the phrase
              const bodyTxt = (document.body && document.body.innerText || '').toLowerCase();
              if (bodyTxt.includes('system is busy') || bodyTxt.includes('try again later')) {
                return true;
              }
              return false;
            }
            """
        )
        if res:
            return True
    except Exception:
        pass

    # Locator/text-based fallback
    try:
        # If element with ID is visible according to Playwright
        if ctx.locator(Locators.BUSY_ID).first.is_visible(timeout=300):
            return True
    except Exception:
        pass
    try:
        # Or text "System is busy" visible somewhere
        if ctx.locator(Locators.BUSY_TEXT).first.is_visible(timeout=300):
            return True
    except Exception:
        pass

    return False


def _is_404_in_context(ctx) -> bool:
    """Detect a 404 page indicator within a context (page or frame)."""
    try:
        # Fast text scan via JS for robustness
        hit = ctx.evaluate(
            """
            () => {
              const txt = (document.body && document.body.innerText || '').toLowerCase();
              if (!txt) return false;
              if (txt.includes('404: page not found')) return true;
              if (txt.includes('page not found') && txt.includes('404')) return true;
              return false;
            }
            """
        )
        if hit:
            return True
    except Exception:
        pass
    try:
        if ctx.locator(Locators.PAGE_NOT_FOUND_TEXT).first.is_visible(timeout=200):
            return True
    except Exception:
        pass
    return False


def _is_404(page: Page) -> bool:
    if _is_404_in_context(page):
        return True
    try:
        for fr in page.frames:
            try:
                if _is_404_in_context(fr):
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def _abort_if_404(page: Page) -> None:
    if _is_404(page):
        print("[checker] 404: Page Not Found detected. Exiting.")
        sys.exit(4)


def _is_system_busy(page: Page) -> bool:
    # Check in main page
    if _check_busy_in_context(page):
        return True
    # Check all iframes as well
    try:
        for fr in page.frames:
            try:
                if _check_busy_in_context(fr):
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def _check_availability(page: Page) -> str:
    # Returns one of: 'busy', 'available', 'not_available'

    # Actively wait up to ~10s for either busy banner or availability view
    status = _wait_for_availability_state(page, timeout_ms=10000)
    if status != "unknown":
        return status

    return "not_available"


def _wait_for_availability_state(page: Page, timeout_ms: int = 10000) -> str:
    """Wait until we can confidently say 'busy' or 'available'.
    Returns 'unknown' if nothing definitive appears within the timeout.
    """
    deadline = time.time() + (timeout_ms / 1000.0)
    while time.time() < deadline:
        # Exit immediately if we land on a 404
        _abort_if_404(page)
        try:
            if _is_system_busy(page):
                print("[checker] Detected 'system is busy' after wait")
                return "busy"
        except Exception:
            pass

        # Availability signals
        try:
            if page.locator(Locators.DATEPICKER).first.is_visible(timeout=200):
                print("[checker] Datepicker visible; availability view")
                return "available"
        except Exception:
            pass
        try:
            if page.locator(Locators.APPOINTMENT_DATE_TEXT).first.is_visible(timeout=200):
                print("[checker] Date of appointment visible; availability view")
                return "available"
        except Exception:
            pass

        time.sleep(0.25)
    print("[checker] nothing found???")
    return "unknown"


def _read_selected_facility(page: Page) -> tuple[str, str]:
    """Return currently selected facility (value, label). Empty strings if not found."""
    try:
        value = page.evaluate(
            "sel => (sel = document.querySelector(sel)) ? sel.value || '' : ''",
            Locators.FACILITY_SELECT,
        )
        label = page.evaluate(
            "sel => { const el = document.querySelector(sel); if (!el) return ''; const opt = el.selectedOptions && el.selectedOptions[0]; return (opt && (opt.label || opt.textContent || '')).trim(); }",
            Locators.FACILITY_SELECT,
        )
        return value or "", label or ""
    except Exception:
        return "", ""


def _switch_to_other_facility(page: Page) -> str | None:
    """Toggle consulate facility between Almaty and Astana when possible.
    Returns the newly selected value, or None if unchanged/failed.
    """
    try:
        # Ensure select is present
        page.locator(Locators.FACILITY_SELECT).first.wait_for(state="visible", timeout=5000)
    except PlaywrightTimeoutError:
        return None

    current_value, current_label = _read_selected_facility(page)

    # Prefer value-based toggle as user provided (135 <-> 134). Fallback by label.
    target_value: str | None = None
    if current_value in ("135", "134"):
        target_value = "134" if current_value == "135" else "135"
    else:
        lbl = (current_label or "").lower()
        if "almaty" in lbl:
            target_value = None  # try by label first
        elif "astana" in lbl:
            target_value = None

    try:
        if target_value is not None:
            selected = page.select_option(Locators.FACILITY_SELECT, value=target_value)
        else:
            # Fallback: choose the first non-empty option with value != current
            # Attempt specific labels first for robustness across locales.
            picked = False
            for label in ("Astana", "Almaty"):
                try:
                    selected = page.select_option(Locators.FACILITY_SELECT, label=label)
                    if selected:
                        picked = True
                        break
                except Exception:
                    continue
            if not picked:
                # Generic: iterate options via JS and pick an alternative value
                alt_value = page.evaluate(
                    "sel => {\n"
                    "  const el = document.querySelector(sel); if (!el) return null;\n"
                    "  for (const o of el.options) {\n"
                    "    if (o.value && o.value !== el.value) return o.value;\n"
                    "  }\n"
                    "  return null;\n"
                    "}",
                    Locators.FACILITY_SELECT,
                )
                if not alt_value:
                    return None
                selected = page.select_option(Locators.FACILITY_SELECT, value=alt_value)

        if not selected:
            return None

        # Wait briefly for UI to react: either busy banner or datepicker/view changes
        try:
            page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        # Wait for one of these signals, best-effort
        try:
            page.locator(Locators.DATEPICKER).first.wait_for(state="visible", timeout=4000)
        except Exception:
            # Or busy banner attaches
            try:
                page.locator(Locators.BUSY_ID).first.wait_for(state="attached", timeout=1500)
            except Exception:
                pass

        new_value, _ = _read_selected_facility(page)
        return new_value or None
    except Exception:
        return None


def _check_other_location_if_busy(page: Page) -> str:
    """If current view shows busy, toggle facility and re-check. Returns status string."""
    if not _is_system_busy(page):
        return _check_availability(page)

    switched = _switch_to_other_facility(page)
    if not switched:
        # Could not switch; remain busy state for this cycle
        return "busy"

    # After switching, re-evaluate
    return _check_availability(page)


def login_and_check_loop(on_event: Optional[Callable[[str, object], None]] = None) -> None:
    """
    Keeps a browser open indefinitely and checks availability on a loop.
    - Reloads the current page every 20–40 seconds.
    - If the session requires sign-in, performs login.
    - Calls on_event(status, info) with status in {available, busy, not_available, login, error}.
    """
    cfg = Config.from_env()
    if not cfg.email or not cfg.password:
        raise RuntimeError("AIS_EMAIL and AIS_PASSWORD must be set")

    base = f"https://ais.usvisa-info.com/{cfg.locale_path}/niv"
    sign_in_url = f"{base}/users/sign_in"

    print(
        f"[checker] Launching browser (headless={cfg.headless}, slow_mo={cfg.slow_mo_ms}ms, devtools={cfg.devtools}) with profile {cfg.user_data_dir}"
    )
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
            devtools=cfg.devtools,
            slow_mo=cfg.slow_mo_ms,
        )
        if cfg.enable_trace:
            try:
                context.tracing.start(screenshots=True, snapshots=True, sources=True)
            except Exception:
                pass

        page = context.new_page()
        page.goto(sign_in_url, wait_until="domcontentloaded", timeout=45000)
        _abort_if_404(page)
        _accept_cookies_if_present(page)

        iteration = 0
        while True:
            iteration += 1
            try:
                # If we are on sign-in, perform login
                _handle_login_prompts(page)
                if _is_on_signin(page):
                    if on_event:
                        on_event("login")
                    _perform_login(page, cfg)

                _handle_login_prompts(page)
                if _is_on_signin(page):
                    if on_event:
                        on_event("login")
                    _perform_login(page, cfg)

                # Ensure we’re on dashboard/case area
                if not page.url.startswith(base):
                    page.goto(base, wait_until="domcontentloaded", timeout=45000)
                _abort_if_404(page)
                _accept_cookies_if_present(page)
                _enter_case_area(page)

                # Try to open reschedule flow and check status
                opened = _open_reschedule_flow(page)
                status = _check_availability(page) if opened else "not_available"
                # If system is busy, try switching facility and re-check once
                if status == "busy":
                    alt_status = _check_other_location_if_busy(page)
                    # If alternative is not busy, prefer its status for this cycle
                    if alt_status != "busy":
                        status = alt_status
                _screenshot(page, cfg, f"loop-{status}")
                if on_event:
                    info = page if status == "available" else None
                    on_event(status, info)

                # Pause the loop on availability so user can act without reloads
                if status == "available":
                    print(
                        "[checker] Availability detected; pausing checks to allow reschedule. "
                        "Leave this process running to keep the browser open."
                    )
                    # Indefinite sleep; do not reload/close while user interacts
                    while True:
                        time.sleep(3600)

            except Exception as e:
                print(f"[checker] Loop error: {e}")
                _screenshot(page, cfg, "loop-error")
                if on_event:
                    on_event("error", e)

            delay = random.uniform(80.0, 120.0)
            print(f"[checker] Iteration {iteration} complete; sleeping {delay:.1f}s")
            time.sleep(delay)

            try:
                page.reload(wait_until="domcontentloaded", timeout=45000)
                _abort_if_404(page)
            except Exception:
                # If reload fails (e.g., 500 or navigation error), go back to base
                try:
                    page.goto(base, wait_until="domcontentloaded", timeout=45000)
                    _abort_if_404(page)
                except Exception as e:
                    print(f"[checker] Navigation recovery failed: {e}")
                    # continue loop; next cycle may recover


def attention_notify(page: Page) -> None:
    """Try to bring the browser to front and play a sound.
    Never closes the page/browser. Best-effort across OSes.
    """
    cfg = Config.from_env()

    # Bring tab to front (within the browser)
    try:
        page.bring_to_front()
    except Exception:
        pass

    # Try OS-level focus
    try:
        if sys.platform == "darwin":
            # Try to activate Chromium; ignore failures
            for app in ["Chromium"]:
                try:
                    subprocess.run([
                        "osascript", "-e", f'tell application "{app}" to activate'
                    ], check=False, timeout=2)
                except Exception:
                    pass
        elif sys.platform.startswith("linux"):
            # Best-effort: wmctrl may not be installed; ignore errors
            try:
                subprocess.run(["wmctrl", "-a", "Chromium"], check=False, timeout=2)
            except Exception:
                pass
        elif sys.platform.startswith("win"):
            # No simple built-in; rely on the tab front and sound below
            pass
    except Exception:
        pass

    # Play sound: multiple fallbacks
    played = False
    try:
        if sys.platform == "darwin":
            # Built-in macOS sounds
            for _ in range(10):
                subprocess.run(["afplay", "/System/Library/Sounds/Ping.aiff"], check=False)
            played = True
        elif sys.platform.startswith("win"):
            try:
                import winsound  # type: ignore
                for _ in range(3):
                    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                played = True
            except Exception:
                pass
        elif sys.platform.startswith("linux"):
            # Try paplay/aplay common sounds
            for cmd, sound in (
                (["paplay", "/usr/share/sounds/freedesktop/stereo/complete.oga"], True),
                (["aplay", "/usr/share/sounds/alsa/Front_Center.wav"], True),
            ):
                try:
                    subprocess.run(cmd, check=False)
                    played = True
                    break
                except Exception:
                    continue
    except Exception:
        pass

    # WebAudio beep inside the page (works even if OS sound failed)
    try:
        page.evaluate(
            """
            () => {
              try {
                const ctx = new (window.AudioContext || window.webkitAudioContext)();
                for (let i = 0; i < 3; i++) {
                  const o = ctx.createOscillator();
                  const g = ctx.createGain();
                  o.type = 'sine';
                  o.frequency.setValueAtTime(880, ctx.currentTime);
                  g.gain.setValueAtTime(0.0001, ctx.currentTime);
                  g.gain.exponentialRampToValueAtTime(0.3, ctx.currentTime + 0.01);
                  o.connect(g).connect(ctx.destination);
                  o.start(ctx.currentTime + i * 0.25);
                  o.stop(ctx.currentTime + i * 0.25 + 0.2);
                }
              } catch (_) {}
            }
            """
        )
        played = True or played
    except Exception:
        pass

    # Terminal bell as last resort
    if not played:
        try:
            for _ in range(3):
                print("\a", end="", flush=True)
                time.sleep(0.2)
        except Exception:
            pass
