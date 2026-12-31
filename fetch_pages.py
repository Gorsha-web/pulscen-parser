import sys
from playwright.sync_api import sync_playwright
from playwright_stealth import Stealth

def fetch_pages(base_url: str, max_pages: int = 4):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(locale="ru-RU", viewport={"width": 1920, "height": 1080})
        Stealth().apply_stealth_sync(context)
        page = context.new_page()
        for i in range(1, max_pages + 1):
            url = base_url if i == 1 else f"{base_url}?page={i}"
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            out_name = f"page_{i}.html"
            with open(out_name, "w", encoding="utf-8") as f:
                f.write(page.content())
            print(f"Saved {out_name}: {page.title()}")
        browser.close()

if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "https://pulscen.ru"
    pages = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    fetch_pages(target, pages)