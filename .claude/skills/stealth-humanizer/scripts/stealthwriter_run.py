"""Get several humanized copies of each chunk from StealthWriter, using Chrome.

Opens your installed Google Chrome with its own profile folder (so your normal
Chrome stays untouched). The first time, log in to StealthWriter in that
window yourself; the script waits for you and remembers the login.

Usage:
    python stealthwriter_run.py work/chunk_*.txt --copies 10 --out work/copies
    python stealthwriter_run.py --inspect --out work/inspect     # dump the page structure

Output: work/copies/chunk_01/v01.txt ... v10.txt, one file per copy. Files that
already exist are skipped, so a stopped run continues where it left off.

The page selectors live in stealthwriter.json next to this script. If
StealthWriter changes its page, run --inspect and update that file.
"""
import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import Error as PWError
from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
LIMIT_WORDS = re.compile(r"(out of (credits|words)|insufficient (credits|words)|word limit|"
                         r"upgrade (your )?plan|not enough (credits|words)|limit reached)", re.I)
CAPTCHA = "iframe[src*='captcha'], iframe[src*='turnstile'], iframe[title*='challenge' i]"


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def wait_for_login(page, cfg, timeout_min):
    page.goto(cfg["url"], wait_until="domcontentloaded")
    deadline = time.time() + timeout_min * 60
    asked = False
    while time.time() < deadline:
        if page.locator(cfg["input"]).first.is_visible() and "sign-in" not in page.url:
            return
        if not asked:
            log("Please log in to StealthWriter in the Chrome window. Waiting...")
            asked = True
        time.sleep(3)
        if "sign-in" not in page.url and cfg["url"] not in page.url:
            page.goto(cfg["url"], wait_until="domcontentloaded")
    sys.exit("Timed out waiting for login.")


def wait_for_captcha(page):
    if page.locator(CAPTCHA).count():
        log("A verification check is showing. Please complete it in the Chrome window.")
        while page.locator(CAPTCHA).count():
            time.sleep(3)


def read_output(page, cfg):
    loc = page.locator(cfg["output"]).first
    if loc.evaluate("e => e.tagName") in ("TEXTAREA", "INPUT"):
        return loc.input_value().strip()
    return loc.inner_text().strip()


def humanize_once(page, cfg, text, previous):
    box = page.locator(cfg["input"]).first
    box.click()
    box.fill("")
    box.fill(text)
    for step in cfg.get("before_run", []):  # e.g. pick a mode or level
        page.locator(step).first.click()
    page.locator(cfg["button"]).first.click()

    deadline = time.time() + cfg.get("timeout_s", 240)
    last, stable_since = None, None
    while time.time() < deadline:
        wait_for_captcha(page)
        body = page.locator("body").inner_text()
        if LIMIT_WORDS.search(body):
            sys.exit("StealthWriter reports a credit or word limit. Stopped; finished copies are saved.")
        try:
            out = read_output(page, cfg)
        except PWTimeout:
            out = ""
        busy = cfg.get("busy") and page.locator(cfg["busy"]).count() > 0
        ready = len(out.split()) >= 0.5 * len(text.split()) and out != previous and not busy
        if ready and out == last:
            if stable_since and time.time() - stable_since >= 3:
                return out
        else:
            stable_since = time.time()
        last = out
        time.sleep(1)
    raise RuntimeError("No finished output before the timeout.")


def inspect(page, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    info = page.evaluate("""() => {
      const pick = e => ({tag: e.tagName.toLowerCase(), id: e.id, cls: e.className && String(e.className).slice(0, 120),
        name: e.getAttribute('name'), aria: e.getAttribute('aria-label'), ph: e.getAttribute('placeholder'),
        role: e.getAttribute('role'), ce: e.getAttribute('contenteditable'), testid: e.getAttribute('data-testid'),
        text: (e.innerText || e.value || '').trim().slice(0, 80)});
      return {
        url: location.href,
        inputs: [...document.querySelectorAll('textarea, input, [contenteditable="true"]')].map(pick),
        buttons: [...document.querySelectorAll('button, [role="button"]')].map(pick),
      };
    }""")
    (out_dir / "page.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    (out_dir / "page.html").write_text(page.content(), encoding="utf-8")
    page.screenshot(path=str(out_dir / "page.png"), full_page=True)
    log(f"Saved page structure to {out_dir}")


def main():
    try:
        run()
    except PWError as err:
        if "closed" in str(err).lower():
            sys.exit("The Chrome window was closed, so the run stopped. Finished copies are saved; "
                     "run the same command again to continue.")
        raise


def run():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("chunks", type=Path, nargs="*")
    ap.add_argument("--copies", type=int, default=10)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--config", type=Path, default=HERE / "stealthwriter.json")
    ap.add_argument("--profile", type=Path, default=HERE.parent / ".browser-profile")
    ap.add_argument("--login-timeout", type=int, default=15, help="minutes to wait for you to log in")
    ap.add_argument("--inspect", action="store_true", help="only save the humanizer page structure")
    args = ap.parse_args()
    if not args.inspect and not args.chunks:
        ap.error("give chunk files, or --inspect")
    cfg = json.loads(args.config.read_text(encoding="utf-8"))

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(args.profile), channel="chrome", headless=False, viewport={"width": 1366, "height": 900})
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        if args.inspect:
            wait_for_login(page, cfg, args.login_timeout)
            time.sleep(5)
            inspect(page, args.out)
            ctx.close()
            return
        wait_for_login(page, cfg, args.login_timeout)
        for chunk in args.chunks:
            text = chunk.read_text(encoding="utf-8").strip()
            folder = args.out / chunk.stem
            folder.mkdir(parents=True, exist_ok=True)
            previous = ""
            for i in range(1, args.copies + 1):
                target = folder / f"v{i:02d}.txt"
                if target.exists():
                    previous = target.read_text(encoding="utf-8").strip()
                    continue
                for attempt in (1, 2):
                    try:
                        out = humanize_once(page, cfg, text, previous)
                        break
                    except (RuntimeError, PWTimeout) as err:
                        log(f"{chunk.stem} copy {i}: {err} (attempt {attempt})")
                        page.goto(cfg["url"], wait_until="domcontentloaded")
                else:
                    sys.exit(f"Giving up on {chunk.stem} copy {i}. Run --inspect if the page changed.")
                target.write_text(out + "\n", encoding="utf-8")
                previous = out
                log(f"{chunk.stem}: saved copy {i}/{args.copies} ({len(out.split())} words)")
                time.sleep(random.uniform(3, 6))  # don't hammer the site
        ctx.close()
    log("Done.")


if __name__ == "__main__":
    main()
