"""Capture real browser screenshots of every Streamlit dashboard tab via headless Chrome CDP."""

from __future__ import annotations

import asyncio
import base64
import json
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import websockets

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
APP_URL = "http://127.0.0.1:8501"
DEBUG_PORT = 9222
OUT_DIR = Path(__file__).resolve().parent.parent / "docs" / "screenshots"

TAB_SPECS = [
    ("Overview & Timeline", "01_overview_timeline.png", 1750),
    ("Activity & Low-Activity Heatmaps", "02_heatmaps.png", 1350),
    ("Patterns & Distributions", "03_patterns_comparisons.png", 4100),
    ("Anomalies & Data Quality", "04_anomalies_data_quality.png", 3580),
    ("Methodology & Limits", "05_methodology_limits.png", 3100),
]


def wait_for_http(url: str, timeout: float = 45.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                if resp.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.5)
            continue
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {url}")


def _fetch_json(url: str, timeout: float = 5.0) -> list[dict]:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


async def cdp_send(ws, msg_id: int, method: str, params: dict | None = None) -> dict:
    payload: dict = {"id": msg_id, "method": method}
    if params:
        payload["params"] = params
    await ws.send(json.dumps(payload))
    while True:
        raw = await ws.recv()
        data = json.loads(raw)
        if data.get("id") == msg_id:
            if "error" in data:
                raise RuntimeError(f"CDP error in {method}: {data['error']}")
            return data.get("result", {})


async def wait_for_streamlit_ready(ws, msg_id_start: int, timeout: float = 60.0) -> int:
    msg_id = msg_id_start
    deadline = time.time() + timeout
    while time.time() < deadline:
        msg_id += 1
        res = await cdp_send(
            ws,
            msg_id,
            "Runtime.evaluate",
            {
                "expression": """
                (() => {
                    const metrics = document.querySelectorAll('[data-testid="stMetric"]').length;
                    const tabs = document.querySelectorAll('[role="tab"]').length;
                    const running = document.querySelector('[data-testid="stStatusWidget"]');
                    return JSON.stringify({ metrics, tabs, busy: !!running });
                })()
                """,
                "returnByValue": True,
            },
        )
        val = json.loads(res.get("result", {}).get("value", "{}"))
        if val.get("metrics", 0) >= 5 and val.get("tabs", 0) >= 5 and not val.get("busy"):
            return msg_id
        await asyncio.sleep(1.0)
    raise RuntimeError("Streamlit app did not become ready in time.")


async def capture_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wait_for_http(APP_URL, timeout=45.0)

    user_data_dir = Path(tempfile.mkdtemp(prefix="ferry_chrome_profile_"))

    proc = await asyncio.to_thread(
        subprocess.Popen,
        [
            CHROME_PATH,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            f"--remote-debugging-port={DEBUG_PORT}",
            f"--user-data-dir={user_data_dir}",
            "--window-size=1440,1400",
            APP_URL,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        await asyncio.to_thread(wait_for_http, f"http://127.0.0.1:{DEBUG_PORT}/json/list", 20.0)
        targets = await asyncio.to_thread(
            _fetch_json, f"http://127.0.0.1:{DEBUG_PORT}/json/list", 5.0
        )
        page_target = next(t for t in targets if t.get("type") == "page")
        ws_url = page_target["webSocketDebuggerUrl"]

        async with websockets.connect(ws_url, max_size=50 * 1024 * 1024) as ws:
            msg_id = 1
            await cdp_send(ws, msg_id, "Page.enable")
            msg_id = await wait_for_streamlit_ready(ws, msg_id)
            await asyncio.sleep(2.5)  # allow Plotly JS charts to finish painting

            for tab_name, filename, height in TAB_SPECS:
                msg_id += 1
                await cdp_send(
                    ws,
                    msg_id,
                    "Emulation.setDeviceMetricsOverride",
                    {"width": 1440, "height": height, "deviceScaleFactor": 1, "mobile": False},
                )
                msg_id += 1
                await cdp_send(
                    ws,
                    msg_id,
                    "Runtime.evaluate",
                    {
                        "expression": f"""
                        (() => {{
                            const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
                            const target = tabs.find(t => t.innerText.includes({json.dumps(tab_name)}));
                            if (target) target.click();
                            return !!target;
                        }})()
                        """,
                        "returnByValue": True,
                    },
                )
                await asyncio.sleep(2.5)

                # Check for visible errors and Plotly chart counts
                msg_id += 1
                check = await cdp_send(
                    ws,
                    msg_id,
                    "Runtime.evaluate",
                    {
                        "expression": """
                        (() => {
                            const errs = document.querySelectorAll('[data-testid="stException"]').length;
                            const plots = document.querySelectorAll('.js-plotly-plot').length;
                            return JSON.stringify({ errs, plots });
                        })()
                        """,
                        "returnByValue": True,
                    },
                )
                stats = json.loads(check.get("result", {}).get("value", "{}"))

                msg_id += 1
                shot = await cdp_send(
                    ws,
                    msg_id,
                    "Page.captureScreenshot",
                    {"format": "png", "captureBeyondViewport": False},
                )
                out_file = OUT_DIR / filename
                out_file.write_bytes(base64.b64decode(shot["data"]))
                print(
                    f"Saved {out_file.name} ({out_file.stat().st_size:,} bytes) | "
                    f"tab='{tab_name}' | plots={stats.get('plots')} | errors={stats.get('errs')}"
                )
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        # Clean temporary Chrome profile directory after Chrome releases locks
        proc.wait(timeout=5)
        for _ in range(5):
            shutil.rmtree(user_data_dir, ignore_errors=True)
            if not user_data_dir.exists():
                break
            await asyncio.sleep(0.3)


if __name__ == "__main__":
    asyncio.run(capture_all())
