"""Playwright helpers for real, repeatable screenshots of a running app.

Copy into the companion repo as scripts/screenshots/capture.py and write one small
script per article next to it, e.g. scripts/screenshots/part2.py:

    from capture import serve, browser_page, wait_until_stable, shot

    with serve(["uv", "run", "uvicorn", "app:app", "--port", "{port}"], cwd="part-2") as base:
        with browser_page() as page:
            page.goto(f"{base}/docs")
            wait_until_stable(page)
            shot(page, "part-2/01-swagger.png")

Run:  uv run --with playwright==1.55.0 python scripts/screenshots/part2.py
First time only:  uv run --with playwright==1.55.0 playwright install chromium
"""

from __future__ import annotations

import contextlib
import os
import socket
import subprocess
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

REPO = Path(__file__).resolve().parents[2]
OUT = Path(os.getenv("SHOTS_DIR", REPO / "docs" / "screenshots"))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def serve(cmd: list[str], cwd: str | Path = ".", ready_path: str = "/", timeout_s: int = 90):
    """Start a server on a free port ({port} in cmd is replaced) and yield its base URL.

    A fresh process per demo keeps in-memory state from one capture leaking into the next.
    """
    port = free_port()
    proc = subprocess.Popen(
        [c.replace("{port}", str(port)) for c in cmd],
        cwd=REPO / cwd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            with contextlib.suppress(OSError):
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            if proc.poll() is not None:
                raise RuntimeError(f"server exited early: {cmd}")
            time.sleep(0.5)
        time.sleep(1)
        yield base
    finally:
        proc.terminate()
        with contextlib.suppress(Exception):
            proc.wait(timeout=10)


@contextlib.contextmanager
def browser_page(width: int = 1440, height: int = 900, dark: bool = False):
    """A Chromium page at retina scale. Pick a height that fits the content you show."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(
            viewport={"width": width, "height": height},
            device_scale_factor=2,
            color_scheme="dark" if dark else "light",
        )
        try:
            yield page
        finally:
            browser.close()


def wait_until_stable(page: Page, settle_ms: int = 1500, timeout_s: int = 120) -> None:
    """Wait until the page text stops changing (streams finished, spinners gone).

    Prefer a specific selector when you have one (page.wait_for_selector); this is the
    fallback that works for streamed chat UIs and dashboards.
    """
    last, stable_since, start = None, time.time(), time.time()
    while time.time() - start < timeout_s:
        text = page.evaluate("() => document.body.innerText")
        if text != last:
            last, stable_since = text, time.time()
        elif (time.time() - stable_since) * 1000 >= settle_ms:
            return
        page.wait_for_timeout(300)


def shot(page: Page, name: str, min_kb: int = 20, full_page: bool = False) -> Path:
    """Save a screenshot and refuse blank or error pages."""
    body = page.evaluate("() => document.body.innerText").lower()
    for marker in ("internal server error", "traceback (most recent call last)", "502 bad gateway", "this site can"):
        if marker in body:
            raise RuntimeError(f"refusing to save {name}: page shows {marker!r}")
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(path), full_page=full_page)
    size_kb = path.stat().st_size // 1024
    if size_kb < min_kb:
        raise RuntimeError(f"{name} is only {size_kb} KB: probably blank. Look at it.")
    print(f"saved {path.relative_to(REPO)}")
    return path
