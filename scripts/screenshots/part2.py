"""Part 2 screenshots: search and questions over the 45 synthetic receipts.

Fill the database first:
    cd part-2-search && uv run --env-file .env python scripts/ingest_all.py
Then:
    uv run --no-project --with playwright==1.55.0 python scripts/screenshots/part2.py
Search and questions call Gemini, so the server needs the key in .env.
"""

import os

from capture import browser_page, serve, shot, wait_until_stable

os.environ |= {"SHOEBOX_DB": "shoebox.db", "SHOEBOX_FILES": "files"}
CMD = ["uv", "run", "--env-file", ".env", "uvicorn", "shoebox.app:app",
       "--port", "{port}"]  # fmt: skip


def ask(page, question: str) -> None:
    page.fill("#ask", question)
    page.click("#askform button")
    page.wait_for_selector("#answer .spec", timeout=60_000)
    page.mouse.move(5, 5)


with serve(CMD, cwd="part-2-search") as base:
    with browser_page(1440, 960) as page:
        page.goto(base)
        page.wait_for_selector("tr[data-id]")

        page.fill("#q", "taxi from Heathrow")
        page.click("#searchform button")
        page.wait_for_function(
            "() => document.querySelectorAll('tr[data-id]').length <= 8")
        page.click("tr[data-id]")
        page.wait_for_selector("#detail dl")
        page.mouse.move(5, 5)
        wait_until_stable(page)
        shot(page, "part-2/search.png")

        page.goto(base)  # fresh page: no receipt selected
        page.wait_for_selector("tr[data-id]")
        ask(page, "How much did I spend on transport in October?")
        wait_until_stable(page)
        shot(page, "part-2/ask-currencies.png")

        ask(page, "Spending by category in November")
        wait_until_stable(page)
        shot(page, "part-2/ask-grouped.png")
