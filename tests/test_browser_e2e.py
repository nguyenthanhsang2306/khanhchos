"""Playwright end-to-end browser tests against live KhanhChosDemoServer (Desktop 1366x900 & Mobile 390x844)."""
from __future__ import annotations

import asyncio
import io
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from typing import Optional

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services.demo_server import KhanhChosDemoServer  # noqa: E402

SIM_DIR = REPO_ROOT / "sim"
SCREENSHOT_DIR = REPO_ROOT / "tests" / "artifacts" / "screenshots"

CHROME_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]


def find_system_browser() -> Optional[Path]:
    for cand in CHROME_CANDIDATES:
        if cand and str(cand) and cand.is_file():
            return cand
    return None


def find_sim_entrypoint() -> Optional[Path]:
    for name in ("index.html", "KhanhChos_Studio.html"):
        p = SIM_DIR / name
        if p.is_file():
            return p
    return None


class _LiveServerThread:
    """Runs KhanhChosDemoServer(port=0) cleanly in a background thread."""

    def __init__(self) -> None:
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.server: Optional[KhanhChosDemoServer] = None
        self.port: int = 0
        self._ready = threading.Event()
        self._exc: Optional[BaseException] = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        try:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.server = KhanhChosDemoServer(host="127.0.0.1", port=0, hello_timeout_sec=5.0)
            self.port = self.loop.run_until_complete(self.server.start())
            self._ready.set()
            self.loop.run_forever()
        except BaseException as exc:  # pragma: no cover
            self._exc = exc
            self._ready.set()
        finally:
            if self.loop is not None and self.server is not None:
                try:
                    self.loop.run_until_complete(self.server.close())
                except Exception:
                    pass
                self.loop.close()

    def start(self) -> str:
        self._thread.start()
        if not self._ready.wait(timeout=10.0):
            raise TimeoutError("KhanhChosDemoServer failed to bind within 10s")
        if self._exc is not None:
            raise self._exc
        return f"http://127.0.0.1:{self.port}"

    def stop(self) -> None:
        if self.loop is not None and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout=5.0)


def _click_first(page, selectors: list[str], timeout_ms: int = 2000) -> bool:
    for sel in selectors:
        loc = page.locator(sel)
        try:
            if loc.count() > 0:
                target = loc.first
                if target.is_visible():
                    target.click(timeout=timeout_ms)
                    return True
        except Exception:
            continue
    return False


def _fill_and_send_query(page, text: str) -> None:
    inp_selectors = ["#query", "input[type='text'][placeholder*='Hỏi']", "input[name='query']", "textarea#query", "input[type='text']"]
    filled = False
    for sel in inp_selectors:
        loc = page.locator(sel)
        if loc.count() > 0 and loc.first.is_visible():
            loc.first.fill(text)
            filled = True
            break
    if not filled:
        raise AssertionError("Could not locate query input box (#query)")

    if not _click_first(page, ["#send", "button[type='submit']", "button:has-text('Gửi')", "button[data-action='send']"]):
        page.keyboard.press("Enter")


def _assert_canvas_non_blank(page, canvas_loc) -> None:
    box = canvas_loc.bounding_box()
    if not box or box["width"] < 20 or box["height"] < 20:
        raise AssertionError(f"Canvas bounding box invalid: {box}")

    # 1. Check 2D canvas pixel variance if 2D context exists
    px_info = page.evaluate(
        """() => {
            const canvases = Array.from(document.querySelectorAll('canvas'));
            for (const c of canvases) {
                const r = c.getBoundingClientRect();
                if (r.width < 20 || r.height < 20) continue;
                try {
                    const ctx = c.getContext('2d');
                    if (ctx) {
                        const data = ctx.getImageData(0, 0, Math.min(c.width, 120), Math.min(c.height, 120)).data;
                        let nonZero = 0;
                        let first = [data[0], data[1], data[2]];
                        let diff = 0;
                        for (let i = 0; i < data.length; i += 4) {
                            if (data[i+3] > 0) nonZero++;
                            if (Math.abs(data[i]-first[0]) + Math.abs(data[i+1]-first[1]) + Math.abs(data[i+2]-first[2]) > 8) diff++;
                        }
                        if (nonZero > 50 && diff > 10) return { ok: true, mode: '2d', nonZero, diff };
                    }
                } catch (_) {}
            }
            return { ok: false, count: canvases.length };
        }"""
    )
    if px_info.get("ok"):
        return

    # 2. Fallback for WebGL / 3D canvas: capture element PNG and verify non-uniform pixels
    png_bytes = canvas_loc.screenshot()
    with Image.open(io.BytesIO(png_bytes)) as im:
        rgb = im.convert("RGB")
        extrema = rgb.getextrema()
        spans = [hi - lo for (lo, hi) in extrema]
        if max(spans) < 10:
            raise AssertionError(f"Canvas screenshot appears blank/flat: extrema={extrema}")


def _wait_for_text(page, selectors: list[str], expected_substr: str, timeout_sec: float = 8.0) -> str:
    deadline = time.monotonic() + timeout_sec
    last_seen = ""
    while time.monotonic() < deadline:
        for sel in selectors:
            loc = page.locator(sel)
            if loc.count() > 0:
                txt = (loc.first.inner_text() or "").strip()
                last_seen = txt
                if expected_substr.lower() in txt.lower():
                    return txt
        body_txt = page.locator("body").inner_text()
        if expected_substr.lower() in body_txt.lower():
            return body_txt
        page.wait_for_timeout(120)
    raise AssertionError(f"Timed out waiting for {expected_substr!r}; last seen: {last_seen!r}")


class TestBrowserE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if find_sim_entrypoint() is None:
            raise unittest.SkipTest("sim/index.html or sim/KhanhChos_Studio.html not present yet (awaiting Role D)")

        cls.browser_path = find_system_browser()
        if cls.browser_path is None:
            raise unittest.SkipTest("System Chrome or Edge executable not found for Playwright sync_api")

        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError as exc:
            raise unittest.SkipTest(f"playwright.sync_api unavailable: {exc}") from exc

    def setUp(self) -> None:
        self.server_runner = _LiveServerThread()
        self.base_url = self.server_runner.start()
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self.server_runner.stop()

    def _launch_browser(self, playwright_ctx):
        try:
            return playwright_ctx.chromium.launch(
                executable_path=str(self.browser_path),
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-gpu-sandbox",
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-webgl",
                ],
            )
        except Exception as exc:
            msg = str(exc)
            if any(
                k in msg
                for k in (
                    "Access is denied",
                    "Target page, context or browser has been closed",
                    "Failed to launch",
                    "sandbox",
                    "Permission",
                )
            ):
                self.skipTest(
                    f"Chrome/Edge launch blocked inside current sandbox ({msg[:200]}); run with BypassSandbox=true"
                )
            raise

    def test_desktop_and_mobile_full_e2e(self) -> None:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = self._launch_browser(p)
            try:
                # ---------------- DESKTOP (1366x900) ----------------
                ctx = browser.new_context(viewport={"width": 1366, "height": 900})
                page = ctx.new_page()
                console_errors: list[str] = []
                page_errors: list[str] = []
                page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda err: page_errors.append(str(err)))

                # Deny microphone permission deterministically to verify graceful fallback
                page.add_init_script(
                    """() => {
                        if (!navigator.mediaDevices) {
                            Object.defineProperty(navigator, 'mediaDevices', { value: {}, configurable: true });
                        }
                        navigator.mediaDevices.getUserMedia = async () => {
                            throw new DOMException('Permission denied in QA test', 'NotAllowedError');
                        };
                    }"""
                )

                page.goto(self.base_url, wait_until="domcontentloaded", timeout=15000)
                page.wait_for_timeout(900)

                # Verify Camera-off & Mic-off default state on startup
                body_text = page.locator("body").inner_text()
                self.assertTrue(
                    ("Camera: Tắt" in body_text or "Camera tắt" in body_text or "OV2640" in body_text),
                    "Expected OV2640 / Camera off default indicator in Studio UI",
                )

                # Verify visible canvas renders non-blank
                canvas = page.locator("#model canvas, canvas").first
                _assert_canvas_non_blank(page, canvas)

                # 1. Desktop Robot view screenshot
                _click_first(page, ["#body", "[data-view='body']", "[data-view='robot']", "button:has-text('Robot')"])
                page.wait_for_timeout(350)
                _assert_canvas_non_blank(page, canvas)
                page.screenshot(path=str(SCREENSHOT_DIR / "desktop_robot.png"))

                # 2. Desktop Exploded ("Tách lớp") view screenshot
                self.assertTrue(
                    _click_first(page, ["#split", "[data-view='split']", "[data-view='exploded']", "button:has-text('Tách lớp')"]),
                    "Could not switch to Exploded ('Tách lớp') view",
                )
                page.wait_for_timeout(450)
                _assert_canvas_non_blank(page, canvas)
                page.screenshot(path=str(SCREENSHOT_DIR / "desktop_exploded.png"))

                # 3. Desktop LCD view: Teddyy V3 SDF vs Meme 02c
                self.assertTrue(
                    _click_first(page, ["#flat", "[data-view='flat']", "[data-view='lcd']", "button:has-text('LCD')"]),
                    "Could not switch to LCD view",
                )
                page.wait_for_timeout(350)
                _click_first(page, ["[data-face-mode='sdf']", "[data-lcd-mode='teddyy']", "button:has-text('Teddyy')"])
                page.wait_for_timeout(350)
                _assert_canvas_non_blank(page, page.locator("canvas:visible").first)
                page.screenshot(path=str(SCREENSHOT_DIR / "desktop_lcd_face.png"))

                _click_first(page, ["[data-face-mode='meme']", "[data-lcd-mode='meme']", "button:has-text('Meme 02c')", "button:has-text('Meme')"])
                page.wait_for_timeout(450)
                _assert_canvas_non_blank(page, page.locator("canvas:visible").first)
                page.screenshot(path=str(SCREENSHOT_DIR / "desktop_lcd_meme.png"))

                # Switch back to Teddyy SDF + Robot view for conversational tests
                _click_first(page, ["[data-face-mode='sdf']", "button:has-text('Teddyy')"])
                _click_first(page, ["#body", "[data-view='body']", "button:has-text('Robot')"])
                page.wait_for_timeout(250)

                # 4. Vietnamese queries + diacritic verification + return to "Đang chờ"
                for q_text, expected_reply in [
                    ("Xin chào", "Chào Sang"),
                    ("Bạn thấy gì?", "chậu cây"),
                    ("Đi ngủ", "chợp mắt"),
                    ("Thức dậy", "dậy rồi"),
                ]:
                    _fill_and_send_query(page, q_text)
                    _wait_for_text(page, ["#message", ".subtitle", "[data-role='subtitle']", "body"], expected_reply, timeout_sec=8.0)
                    _wait_for_text(page, ["#status", "[data-role='status']", "body"], "Đang chờ", timeout_sec=8.0)

                # 5. Slow server + Abort mid-speech ("Ngắt lời") -> verify no stale sentence leak
                _click_first(page, ["[data-fault='slow']", "#fault-slow", "button:has-text('Server chậm')", "input[name='slow_ms']"])
                _fill_and_send_query(page, "Xin chào")
                page.wait_for_timeout(150)
                _click_first(page, ["#abort", "[data-action='abort']", "button:has-text('Ngắt lời')"])
                _wait_for_text(page, ["#status", "[data-role='status']", "body"], "Đang chờ", timeout_sec=6.0)
                post_abort_msg = (page.locator("#message").first.inner_text() if page.locator("#message").count() > 0 else "")
                page.wait_for_timeout(550)
                later_msg = (page.locator("#message").first.inner_text() if page.locator("#message").count() > 0 else "")
                self.assertEqual(later_msg, post_abort_msg, "Stale TTS subtitle overwrote post-abort state")
                # Clear slow fault if toggle button
                _click_first(page, ["[data-fault='slow']", "#fault-slow", "button:has-text('Server chậm')"])

                # 5b. Sample voice click followed quickly by Abort must cancel pending 160ms sample detect timer
                sample_btns = page.locator(".sample-btn")
                self.assertGreater(sample_btns.count(), 0)
                pre_abort_msg = (page.locator("#message").first.inner_text() if page.locator("#message").count() > 0 else "")
                sample_btns.first.click()
                page.wait_for_timeout(30)
                abort_btn = page.locator("#abortBtn")
                self.assertTrue(
                    abort_btn.is_visible(),
                    "Expected #abortBtn to become immediately visible while sample voice timer is pending",
                )
                abort_btn.dispatch_event("click")
                _wait_for_text(page, ["#status", "body"], "Đang chờ", timeout_sec=4.0)
                page.wait_for_timeout(320)
                post_sample_msg = (page.locator("#message").first.inner_text() if page.locator("#message").count() > 0 else "")
                post_sample_status = (page.locator("#status").first.inner_text() if page.locator("#status").count() > 0 else "")
                self.assertEqual(post_sample_msg, pre_abort_msg, "Aborted sample voice timer unexpectedly fired a delayed turn")
                self.assertIn("Đang chờ", post_sample_status)

                # 6. Network switch off/on + mid-sentence drop recovery
                if _click_first(page, ["#network", "[data-action='network']", "button:has-text('Mất mạng')", "button:has-text('Mạng')"]):
                    page.wait_for_timeout(300)
                    _click_first(page, ["#network", "[data-action='network']", "button:has-text('Kết nối lại')", "button:has-text('Mạng')"])
                    _wait_for_text(page, ["#status", "[data-role='status']", "body"], "Đang chờ", timeout_sec=8.0)

                if _click_first(page, ["[data-fault='drop']", "button:has-text('Mất mạng giữa câu')"]):
                    _fill_and_send_query(page, "Xin chào")
                    _wait_for_text(page, ["#status", "body"], "Mất kết nối", timeout_sec=6.0)
                    # Clear drop fault / reconnect and verify healthy turn
                    _click_first(page, ["[data-fault='drop']", "button:has-text('Mất mạng giữa câu')"])
                    _click_first(page, ["#btnReconnect", "#network", "button:has-text('Kết nối lại')"])
                    _wait_for_text(page, ["#status", "body"], "Đang chờ", timeout_sec=8.0)

                # 7. Thiếu ampli MAX98357A toggle
                _click_first(page, ["[data-fault='no_amp']", "button:has-text('Thiếu ampli')", "input[name='no_amp']"])
                _fill_and_send_query(page, "Thức dậy")
                _wait_for_text(page, ["#message", "body"], "dậy rồi", timeout_sec=8.0)
                _wait_for_text(page, ["#status", "body"], "Đang chờ", timeout_sec=8.0)

                # 8. Denied Mic permission graceful fallback
                _click_first(page, ["#mic", "[data-action='mic']", "button:has-text('Mic')", "button:has-text('Nói')"])
                page.wait_for_timeout(400)

                self.assertEqual(page_errors, [], f"Desktop uncaught page errors: {page_errors}")
                self.assertEqual(console_errors, [], f"Desktop console errors: {console_errors}")
                ctx.close()

                # ---------------- MOBILE (390x844) ----------------
                m_ctx = browser.new_context(viewport={"width": 390, "height": 844})
                m_page = m_ctx.new_page()
                m_console_errors: list[str] = []
                m_page_errors: list[str] = []
                m_page.on("console", lambda m: m_console_errors.append(m.text) if m.type == "error" else None)
                m_page.on("pageerror", lambda err: m_page_errors.append(str(err)))

                m_page.goto(self.base_url, wait_until="domcontentloaded", timeout=15000)
                m_page.wait_for_timeout(900)
                m_canvas = m_page.locator("canvas:visible").first
                _assert_canvas_non_blank(m_page, m_canvas)
                m_page.screenshot(path=str(SCREENSHOT_DIR / "mobile_robot.png"))

                overflow = m_page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                self.assertLessEqual(overflow, 8, f"Mobile horizontal overflow detected: {overflow}px")
                self.assertEqual(m_page_errors, [], f"Mobile uncaught page errors: {m_page_errors}")
                self.assertEqual(m_console_errors, [], f"Mobile console errors: {m_console_errors}")
                m_ctx.close()
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
