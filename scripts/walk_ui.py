"""Development QA: open every route in system Chrome (Playwright), fail on JS errors, check 390px has no horizontal
scroll, save screenshots.   python scripts/walk_ui.py [base_url] [out_dir]"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "screens")
ROUTES = ["", "wardrobe", "wardrobe/add", "review", "looks", "lab/arena", "lab/board", "lab/evaluate", "lab/weights",
          "lab/models", "profile", "settings"]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    problems = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        for width, height, tag in ((1440, 1000, "desktop"), (390, 844, "phone")):
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            for r in ROUTES + (["wardrobe/1"] if tag == "desktop" else []):
                page.goto(f"{BASE}#/{r}")
                page.wait_for_timeout(1500)
                if page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"):
                    problems.append(f"{tag} #{r}: horizontal scroll")
                page.screenshot(path=str(OUT / f"{tag}-{r.replace('/', '_') or 'today'}.png"), full_page=tag == "desktop")
            problems += [f"{tag}: {e}" for e in errors]
            page.close()
        browser.close()
    print("\n".join(problems) or "OK: no JS errors, no horizontal scroll")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
