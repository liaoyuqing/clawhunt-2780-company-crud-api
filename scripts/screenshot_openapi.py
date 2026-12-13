"""Render the Swagger UI page and save a full-page PNG.

Usage: python scripts/screenshot_openapi.py <docs-url> <output.png>
The URL is passed on the command line so the repository contains no
environment-specific address.
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(
            "usage: python scripts/screenshot_openapi.py <docs-url> <output.png>"
        )
    url, output = sys.argv[1], sys.argv[2]
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector(".opblock", timeout=30000)
        rendered = page.locator(".opblock").count()
        title = page.title()
        page.screenshot(path=target, full_page=True)
        browser.close()
    print(f"page_title={title}")
    print(f"operations_rendered={rendered}")
    print(f"screenshot={target.as_posix()}")


if __name__ == "__main__":
    main()

