"""Part 1 screenshots: the Shoebox inbox over the 45 synthetic receipts.

Fill the database first:
    cd part-1-capture && uv run --env-file .env python scripts/ingest_all.py
Then:
    uv run --no-project --with playwright==1.55.0 python scripts/screenshots/part1.py
"""

import json
import os
import urllib.request

from capture import browser_page, serve, shot, wait_until_stable

os.environ |= {"SHOEBOX_DB": "shoebox.db", "SHOEBOX_FILES": "files"}
CMD = ["uv", "run", "uvicorn", "shoebox.app:app", "--port", "{port}"]


def row_id(base: str, filename: str) -> int:
    rows = json.load(urllib.request.urlopen(f"{base}/api/receipts"))
    return next(r["id"] for r in rows if r["filename"] == filename)


def select(page, rid: int) -> None:
    page.click(f'tr[data-id="{rid}"]')
    page.wait_for_selector("#detail dl")
    page.wait_for_function(
        "() => [...document.querySelectorAll('#detail img')]"
        ".every(i => i.complete && i.naturalWidth > 0)")
    page.mouse.move(5, 5)


with serve(CMD, cwd="part-1-capture") as base:
    with browser_page(1440, 960) as page:
        page.goto(base)
        page.wait_for_selector("tr[data-id]")
        select(page, row_id(base, "r10.jpg"))
        wait_until_stable(page)
        shot(page, "part-1/inbox-photo.png")

        rid = row_id(base, "r29.png")
        page.locator(f'tr[data-id="{rid}"]').scroll_into_view_if_needed()
        page.evaluate("window.scrollBy(0, 260)")
        select(page, rid)
        wait_until_stable(page)
        shot(page, "part-1/inbox-duplicate.png")
