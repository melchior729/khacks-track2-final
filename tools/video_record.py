"""Video recorder v2: drives the seeded app through the judge story while
Playwright records real UI video (not stills).

Live-acting details:
- a visible cursor dot driven by real mouse events (renders inside the video)
- a ripple on every click and on typing focus
- typing with per-key delay; human style "select all, retype" on prefilled
  fields
- hover pauses on cite links, badges, buttons
- smooth multi-step scrolling
- events.jsonl: VIDEO_START plus one entry per stage start -> the assembler
  converts wall times into video times and cuts full-frame caption cards at
  those boundaries (no caption ever sits on top of screen content)
"""
import json
import os
import shutil
import sqlite3
import subprocess
import time
from pathlib import Path

TRACK = Path(r"D:\hackathon\track2\generate-db")
SEED = Path(r"D:\hackathon\track2\amb230_passport.sqlite")
V2 = Path(r"D:\hackathon\track2\.agent_tmp\video2")
SCRATCH = V2 / "amb230_video.sqlite"
BASE = "http://127.0.0.1:8126"
SO = "SO-26-0388"
EM = "Avonbrook/02_Sales/LindqvistHaag/RE_DPP_data_lot_level_followup.eml"
DS = "Avonbrook/03_Purchasing/Alumarel_FR/Fiche_technique_6061-T6_rev2026-05.pdf"

CURSOR_JS = """
(() => {
  const d = document.createElement('div'); d.id = 'dpp-cursor';
  d.style.cssText = 'position:fixed;width:13px;height:13px;border-radius:50%;' +
    'background:rgba(228,80,20,0.55);border:2px solid rgba(180,45,0,0.95);' +
    'z-index:2147483000;pointer-events:none;left:-60px;top:-60px;';
  document.documentElement.appendChild(d);
  document.addEventListener('mousemove', e => {
    d.style.left = (e.clientX - 6) + 'px'; d.style.top = (e.clientY - 6) + 'px';
    window.__dppCursor = [e.clientX, e.clientY];
  }, true);
  const st = document.createElement('style'); st.textContent = `
  @keyframes dppR { from { transform: scale(0.3); opacity: 0.9; }
                    to { transform: scale(2.4); opacity: 0; } }`;
  document.head.appendChild(st);
})();
"""

RIPPLE_JS = """
(([x, y]) => {
  const r = document.createElement('div');
  r.style.cssText = 'position:fixed;width:34px;height:34px;border-radius:50%;' +
    'border:2.5px solid rgba(228,80,20,0.7);z-index:2147482999;' +
    'pointer-events:none;animation:dppR 0.65s ease-out forwards;' +
    'left:' + (x - 17) + 'px;top:' + (y - 17) + 'px;';
  document.documentElement.appendChild(r);
  setTimeout(() => r.remove(), 800);
})
"""


def start_server() -> None:
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Get-NetTCPConnection -LocalPort 8126 -State Listen -ErrorAction SilentlyContinue "
                    "| ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"],
                   capture_output=True)
    time.sleep(1.5)
    V2.mkdir(parents=True, exist_ok=True)
    shutil.copy(SEED, SCRATCH)
    con = sqlite3.connect(SCRATCH)
    try:
        n = con.execute("SELECT COUNT(*) FROM sales_orders").fetchone()[0]
    finally:
        con.close()
    assert n == 1, f"SCRATCH SEEDED WRONG: orders={n} in {SCRATCH}"
    log = V2 / "video_server.log"
    env = dict(os.environ,
               PASSPORT_DB=str(SCRATCH),
               PASSPORT_PORT="8126",
               PASSPORT_LLM_REPLAY_DIR=r"D:\hackathon\track2\.agent_tmp\demo_captures",
               OPENAI_MODEL="demo-model")
    env.pop("OPENAI_API_KEY", None)
    subprocess.Popen([str(TRACK / ".venv" / "Scripts" / "python.exe"), "-m", "app"],
                     cwd=TRACK, env=env, stdout=log.open("wb"), stderr=subprocess.STDOUT)
    import urllib.request
    for _ in range(40):
        try:
            urllib.request.urlopen(BASE + "/review/login", timeout=2)
            return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("server did not start")


class Driver:
    def __init__(self, page, logk: str = "VIDEO_START"):
        self.page = page
        self.log = (V2 / "events.jsonl").open("a", encoding="utf-8")
        if logk:
            self.event(logk)

    def event(self, stage: str) -> None:
        self.log.write(json.dumps({"stage": stage, "t": time.time()}) + "\n")
        self.log.flush()

    def cursor(self) -> list[int]:
        return self.page.evaluate("() => window.__dppCursor || [960, 540]")

    def glide(self, x: int, y: int) -> None:
        cx, cy = self.cursor()
        dist = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
        steps = max(3, min(60, int(dist / 24)))
        total = max(0.22, dist / 1000 * 0.42)
        for i in range(1, steps + 1):
            f = i / steps
            e = f * f * (3 - 2 * f)
            self.page.mouse.move(cx + e * (x - cx), cy + e * (y - cy))
            time.sleep(total / steps)

    def center(self, locator) -> tuple[int, int]:
        bb = locator.bounding_box()
        return int(bb["x"] + bb["width"] / 2), int(bb["y"] + bb["height"] / 2)

    def inner(self, label: str, nth: int = 0):
        sel = (
            f"input[type=submit][value*='{label}'], "
            f"button:not(.small):not(.corr):has-text('{label}'), "
            f"button.small:has-text('{label}')")
        return self.page.locator(sel).nth(nth)

    def moveto(self, locator) -> None:
        x, y = self.center(locator)
        self.glide(x, y)

    def clickel(self, locator) -> None:
        # dwell lets viewers register the rest position before and after acting
        locator.scroll_into_view_if_needed()
        time.sleep(1.2)
        self.moveto(locator)
        time.sleep(1.0)
        x, y = self.center(locator)
        self.page.evaluate(RIPPLE_JS, [x, y])
        locator.click()   # playwright waits + clicks true center; mouse events feed the cursor dot
        time.sleep(1.0)

    def type_into(self, locator, text: str, delay: int = 55) -> None:
        # real mouse move -> click -> select-all -> per-key typing, with holds
        # before and after so each keyboard interaction reads on the video
        self.moveto(locator)
        time.sleep(1.0)
        locator.click()
        time.sleep(1.0)
        x, y = self.cursor()
        self.page.evaluate(RIPPLE_JS, [x, y])
        self.page.keyboard.press("Control+a")
        self.page.type("css=input:focus", text, delay=delay)
        time.sleep(1.0)

    def hover(self, locator, dwell: float = 1.2) -> None:
        self.moveto(locator)
        time.sleep(dwell)

    def scroll_steps(self, total_px: int, step: int = 320) -> None:
        """Chunked scrolls: mouse-wheel like, with a dwell between steps."""
        n = max(1, total_px // step)
        for i in range(n):
            self.page.evaluate("a => window.scrollBy({ top: a, behavior: 'smooth' })", step)
            time.sleep(0.42)
        time.sleep(0.5)


def story(dv: Driver, page) -> None:
    # -- T01 sign in -----------------------------------------------------------------
    dv.event("T01_login")
    page.goto(f"{BASE}/review/login")
    page.wait_for_load_state("domcontentloaded")
    page.evaluate(CURSOR_JS)
    time.sleep(0.8)
    dv.type_into(page.locator("input[name=name]"), "Paul Beaudry")
    dv.type_into(page.locator("input[name=password]"), "demo")
    dv.event("T01_click_signin")
    dv.clickel(dv.inner("Sign in"))

    # -- T02 dashboard look ----------------------------------------------------------
    page.wait_for_load_state("networkidle")
    page.evaluate(CURSOR_JS)
    dv.event("T02_dashboard_look")
    time.sleep(3.2)

    # -- T03 order top ----------------------------------------------------------------
    dv.event("T03_order_look")
    page.goto(f"{BASE}/review/orders/{SO}")
    page.wait_for_load_state("domcontentloaded")
    page.evaluate(CURSOR_JS)
    time.sleep(2.6)

    # -- T04 scroll to sources, hover cite links ---------------------------------------
    dv.event("T04_scroll_sources")
    dv.scroll_steps(560)
    dv.event("T04_hover_sources")
    srcs = page.locator("a.citesrc")
    for i in range(min(2, srcs.count())):
        box = srcs.nth(i).bounding_box()
        if box and box["y"] > 0:
            dv.hover(srcs.nth(i))
    dv.scroll_steps(320)

    # -- T05 import email ---------------------------------------------------------------
    dv.event("T05_email_look")
    page.goto(f"{BASE}/review/import?archive_path={EM}&order={SO}")
    page.wait_for_load_state("domcontentloaded")
    page.evaluate(CURSOR_JS)
    time.sleep(1.2)
    dv.event("T05_click_import")   # order field is prefilled (hidden inputs)
    time.sleep(0.6)
    dv.clickel(dv.inner("Import", 0))
    time.sleep(3.0)                       # replay extraction runs on camera
    page.wait_for_load_state("domcontentloaded")

    # -- T06 review email on the order ----------------------------------------------------
    dv.event("T06_email_review")
    page.goto(f"{BASE}/review/orders/{SO}")
    page.wait_for_load_state("domcontentloaded")
    page.evaluate(CURSOR_JS)
    dv.scroll_steps(600)
    confs = page.locator("form[action*='confirm-order'] button")
    dv.event("T06_click_confirm")
    for _ in range(12):
        if confs.count() == 0:
            break
        dv.clickel(confs.first)
        time.sleep(2.0)
        page.evaluate(CURSOR_JS)
    page.wait_for_load_state("networkidle")
    page.evaluate(CURSOR_JS)
    dv.event("T06_after_confirm")
    time.sleep(2.0)

    # -- T07 import datasheet --------------------------------------------------------------
    dv.event("T07_ds_look")
    page.goto(f"{BASE}/review/import?archive_path={DS}&order={SO}")
    page.wait_for_load_state("domcontentloaded")
    page.evaluate(CURSOR_JS)
    time.sleep(1.0)
    dv.event("T07_click_import")
    time.sleep(0.6)
    dv.clickel(dv.inner("Import", 0))
    time.sleep(4.0)                       # DS extraction runs on camera

    # -- T08 lot claims on the order ---------------------------------------------------------
    dv.event("T08_scroll")
    page.goto(f"{BASE}/review/orders/{SO}")
    page.wait_for_load_state("domcontentloaded")
    page.evaluate(CURSOR_JS)
    dv.scroll_steps(700)
    dv.event("T08_hover_lotval")
    exact = page.locator("a.citesrc").nth(2)
    try:
        dv.hover(exact)
    except Exception:
        pass
    dv.event("T08_first_rows")
    time.sleep(2.0)

    # -- T09 scroll to pool note ---------------------------------------------------------------
    dv.event("T09_pool_note")
    dv.scroll_steps(560)
    time.sleep(2.6)

    # -- T10 order top: requirement pending ------------------------------------------------------
    dv.event("T10_order_top")
    page.goto(f"{BASE}/review/orders/{SO}")
    page.wait_for_load_state("domcontentloaded")
    page.evaluate(CURSOR_JS)
    dv.scroll_steps(520)
    dv.event("T10_pending_look")
    time.sleep(4.0)
    pend = page.locator("span.badge.warn").first
    try:
        dv.hover(pend)
    except Exception:
        pass

    # -- T11 request allocation --------------------------------------------------------------------
    dv.event("T11_click_request")
    dv.clickel(dv.inner("Request material-allocation record"))
    page.wait_for_load_state("networkidle")
    page.evaluate(CURSOR_JS)
    dv.event("T11_after_request")
    time.sleep(2.2)

    # -- T12 product panel, weights -----------------------------------------------------------------
    dv.event("T12_load")
    page.goto(f"{BASE}/review/products/AMB-230")
    page.wait_for_load_state("domcontentloaded")
    page.evaluate(CURSOR_JS)
    dv.scroll_steps(620)
    dv.event("T12_hover_claim")
    rows = page.locator("a.citesrc")
    if rows.count() > 1:
        dv.hover(rows.nth(1))
        dv.hover(rows.nth(0))

    # -- T13 approve 1.42 kg ---------------------------------------------------------------------------
    dv.event("T13_click_approve")
    dv.clickel(page.locator("form:has(input[name='claim_id'][value='11']) button").first)
    page.wait_for_load_state("networkidle")
    page.evaluate(CURSOR_JS)
    dv.event("T13_after_approve")
    time.sleep(2.0)

    # -- T14 publish -------------------------------------------------------------------------------------
    dv.event("T14_publish_look")
    dv.scroll_steps(1500)
    time.sleep(1.2)
    dv.event("T14_click_publish")
    dv.clickel(dv.inner("Publish"))
    page.wait_for_load_state("networkidle")
    page.evaluate(CURSOR_JS)
    dv.event("T14_published_view")
    time.sleep(3.0)

    # -- T15 anon passport + language switch ---------------------------------------------------------------
    dv.event("T15_load_anon")
    anon = page.context.browser.new_context(
        viewport={"width": 1920, "height": 1080},
        record_video_dir=str(V2 / "anon_video"),
        record_video_size={"width": 1920, "height": 1080})
    ap = anon.new_page()
    dva = Driver(ap, logk="T15_anon_video_start")
    ap.goto(f"{BASE}/passport/AMB-230")
    ap.wait_for_load_state("domcontentloaded")
    ap.evaluate(CURSOR_JS)
    dva.event("T15_passport_en")
    time.sleep(4.5)
    dva.event("T15_click_fr")
    dva.clickel(ap.locator("a:has-text('FR')"))
    ap.wait_for_load_state("domcontentloaded")
    ap.evaluate(CURSOR_JS)
    dva.event("T15_passport_fr")
    time.sleep(4.0)
    dva.log.close()
    # give the render loop a beat to flush trailing frames before closing
    page.wait_for_timeout(1500)
    anon.close()
    anon.browser.close()


def probe_payload() -> None:
    """Measure real CSS/font bytes (assembler estimator input). No recording."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = ctx.new_page()
        sizes = {"css": 0, "fonts": 0, "svg": 0}

        def acc(resp):
            ct = resp.headers.get("content-type", "")
            try:
                b = int(resp.headers.get("content-length", "0"))
            except ValueError:
                b = 0
            if "text/css" in ct:
                sizes["css"] += b
            elif "font" in ct:
                sizes["fonts"] += b
            elif "svg" in ct:
                sizes["fonts"] += b  # defensive: keep keys stable
        sizes["svg"] = sizes["svg"]
        page.on("response", acc)
        page.goto(f"{BASE}/review/login")
        page.fill("input[name=name]", "Paul Beaudry")
        page.fill("input[name=password]", "demo")
        page.click("button:has-text('Sign in')")
        page.wait_for_load_state("networkidle")
        page.goto(f"{BASE}/review/orders/{SO}")
        page.wait_for_load_state("networkidle")
        page.goto(f"{BASE}/review/import?archive_path={DS}&order={SO}")
        page.wait_for_load_state("networkidle")
        page.goto(f"{BASE}/passport/AMB-230")
        page.wait_for_load_state("networkidle")
        ctx.close()
        browser.close()
    (V2 / "payload.json").write_text(json.dumps(sizes))
    print("payload:", sizes)


def main() -> None:
    from playwright.sync_api import sync_playwright

    for junk in V2.glob("*"):
        if junk.name in {"video_record.py", "video_server.log", "record_run.log"}:
            continue
        if junk.is_dir():
            shutil.rmtree(junk, ignore_errors=True)
        else:
            junk.unlink()
    start_server()
    probe_payload()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(V2 / "raw_video"),
            record_video_size={"width": 1920, "height": 1080})
        page = context.new_page()
        story(Driver(page), page)
        video = page.video
        context.close()
        webm = str(video.path())
        browser.close()
    (V2 / "video_path.json").write_text(json.dumps(webm))
    print("raw video:", webm)


if __name__ == "__main__":
    main()
