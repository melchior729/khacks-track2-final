"""Bookend recorder: short take against the FINAL-state scratch DB (no reseed).

Closing footage for the v2 cut: post-approval evidence panel, the order page in
its final state (requirements confirmed, follow-up recorded, lots panel).
Uses video_record.py's Driver for identical cursor/ripple/typing visuals.
"""
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

V2 = Path(r"D:\hackathon\track2\.agent_tmp\video2")
sys.path.insert(0, str(V2))
import video_record as vr  # noqa: E402  (constants, Driver, JS helpers)

SCRATCH = vr.SCRATCH
BASE = vr.BASE
SO = vr.SO


def start_server() -> None:
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "$c = Get-NetTCPConnection -LocalPort 8126 -State Listen "
                    "-ErrorAction SilentlyContinue; "
                    "if ($c) { Stop-Process -Id $c[0].OwningProcess -Force }"],
                   capture_output=True)
    time.sleep(1.0)
    con = sqlite3.connect(SCRATCH)
    try:
        orders = con.execute("SELECT COUNT(*) FROM sales_orders").fetchone()[0]
        confirmed = con.execute(
            "SELECT COUNT(*) FROM order_requirements "
            "WHERE match_status='confirmed'").fetchone()[0]
        pubs = con.execute(
            "SELECT COUNT(*) FROM passport_publications").fetchone()[0]
        decisions = con.execute(
            "SELECT COUNT(*) FROM review_decisions").fetchone()[0]
    finally:
        con.close()
    assert orders == 1 and confirmed == 2 and pubs == 1 and decisions == 1, (
        f"scratch DB is not in final state: orders={orders} confirmed={confirmed} "
        f"pubs={pubs} decisions={decisions}")
    with (V2 / "book_server.log").open("w", encoding="utf-8") as log:
        env = dict(os.environ,
                   PASSPORT_DB=str(SCRATCH),
                   PASSPORT_PORT="8126",
                   PASSPORT_LLM_REPLAY_DIR=str(V2.parent / "demo_captures"))
        subprocess.Popen(
            [str(V2.parent.parent / "generate-db" / ".venv" / "Scripts" / "python.exe"),
             "-X", "utf8", "-m", "app"],
            cwd=str(V2.parent.parent / "generate-db"),
            env=env, stdout=log, stderr=subprocess.STDOUT)
    import socket
    for _ in range(40):
        try:
            with socket.create_connection(("127.0.0.1", 8126), timeout=1):
                return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("server did not come up on 8126")


def main() -> None:
    from playwright.sync_api import sync_playwright

    start_server()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(V2 / "book_video"),
            record_video_size={"width": 1920, "height": 1080})
        page = context.new_page()
        dv = vr.Driver(page, logk="BOOK_START")

        # -- B01 sign in (quick re-auth for the closing segment) ----------------
        dv.event("B01_login")
        page.goto(f"{BASE}/review/login")
        page.wait_for_load_state("domcontentloaded")
        page.evaluate(vr.CURSOR_JS)
        time.sleep(0.8)
        dv.type_into(page.locator("input[name=name]"), "Paul Beaudry")
        dv.type_into(page.locator("input[name=password]"), "demo")
        dv.event("B02_click_signin")
        dv.clickel(dv.inner("Sign in"))
        page.wait_for_load_state("networkidle")
        page.evaluate(vr.CURSOR_JS)
        dv.event("B03_dashboard")
        time.sleep(2.4)

        # -- B04 click through from the dashboard to the PO ---------------------
        link = page.locator("a[href*='/review/orders/SO-26-0388']").first
        dv.event("B04_click_po")
        dv.clickel(link)
        page.wait_for_load_state("domcontentloaded")
        page.evaluate(vr.CURSOR_JS)
        dv.event("B05_order_top")
        time.sleep(3.2)
        dv.scroll_steps(520)
        dv.event("B06_order_reqs")
        time.sleep(3.0)
        dv.scroll_steps(520)
        dv.event("B07_lots")
        time.sleep(2.6)

        # -- B08 approved + published evidence panel ----------------------------
        dv.event("B08_panel")
        page.goto(f"{BASE}/review/products/AMB-230")
        page.wait_for_load_state("domcontentloaded")
        page.evaluate(vr.CURSOR_JS)
        time.sleep(1.4)
        dv.scroll_steps(620)
        dv.event("B_panel_weights")
        time.sleep(3.2)

        # -- B10 order page in its final state -----------------------------------
        dv.event("B_order_final")
        page.goto(f"{BASE}/review/orders/{SO}")
        page.wait_for_load_state("domcontentloaded")
        page.evaluate(vr.CURSOR_JS)
        time.sleep(1.2)
        dv.scroll_steps(560)
        dv.event("B_req_followup")
        time.sleep(3.2)
        dv.scroll_steps(500)
        dv.event("B_lots")
        time.sleep(2.6)

        video = page.video
        context.close()
        webm = str(video.path())
        browser.close()
    (V2 / "book_path.json").write_text(webm)
    print("bookend video:", webm)


if __name__ == "__main__":
    main()
