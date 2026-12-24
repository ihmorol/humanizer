"""The practice worker: the real queue, pipeline and gate, with a simulated StealthWriter
and a simulated engine. For the local copy of the product only (`npm run local` in web/).

    python -m worker.practice --config ~/humanizer-local/worker.toml --every 10

It opens no browser and calls no outside service, and emails become .eml files in mail_dir.
It refuses any Supabase that is not on this computer, and its engine is not in
worker/engines, so it can never touch a real order. The text it writes only swaps a few
words. It says nothing about the real quality.
"""
import argparse
import json
import re
import sys
import time
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

from worker import fuse, gate, load_config, mail, queue, read_secret
from worker.engines.base import Usage
from worker.supa import Supabase, SupaError

LOCK_PORT = 8767  # not the real worker's: both may run on one PC
NOTE = "SIMULATED: made by the practice worker, not by StealthWriter and Claude. Only a few words are swapped."
SWAPS = {"utilize": "use", "utilise": "use", "in order to": "to", "additionally": "also", "however": "but", "therefore": "so",
         "demonstrate": "show", "demonstrates": "shows", "shows": "says", "approximately": "about", "assist": "help",
         "ensure": "make sure", "require": "need", "requires": "needs", "reduce": "cut", "increase": "raise",
         "prior to": "before", "regarding": "about", "facilitate": "help", "numerous": "many", "main": "key",
         "renewed": "extended", "while": "and", "commence": "start", "purchase": "buy", "obtain": "get"}
WORDS = re.compile(r"\b(" + "|".join(sorted(SWAPS, key=len, reverse=True)) + r")\b", re.I)


def check_local(cfg):
    if urlsplit(cfg["supabase_url"]).hostname not in ("127.0.0.1", "localhost"):
        sys.exit("the practice worker runs only against the local copy on this computer")


def _swap(match):
    new = SWAPS[match.group(0).lower()]
    return new[0].upper() + new[1:] if match.group(0)[0].isupper() else new


class SW:
    """StealthWriter's two calls: every copy swaps the same few words, and the first round
    of the first chunk scores under the target, so the revision round runs too."""

    def __init__(self, job):
        self.job = Path(job)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def copies(self, chunk, n, start=1):
        text = (self.job / "chunks" / f"{chunk}.txt").read_text(encoding="utf-8")
        for v in range(start, n + 1):
            copy = {"simulated": True, "text": WORDS.sub(_swap, text)}
            (self.job / chunk / f"v{v:02d}.json").write_text(json.dumps(copy), encoding="utf-8")

    def check(self, name):
        return 84 if name == "chunk_01/round-1.txt" else 94


class Engine:
    """Takes each paragraph from the first copy when the gate accepts it, else the original."""
    name, model, timeout = "practice", "simulated", 60

    def version(self):
        return "0"

    def run(self, prompt, job, timeout):
        out = Path(re.search(r"(?m)^Output file: (.+)$", prompt).group(1).strip())
        seen = fuse.snapshot(Path(job), out.parent.name)
        copy = fuse.paragraphs(seen.copies[0]["text"])
        paras = [new if gate.check([old], [new], seen.copies, seen.terms).ok else old
                 for old, new in zip(seen.original, copy)]
        out.write_text("\n\n".join(paras) + "\n", encoding="utf-8")
        with (out.parent / "log.md").open("a", encoding="utf-8") as log:
            log.write(f"# {out.name}\n\n## Things to check\n- {NOTE}\n")
        return Usage(self.name, self.model, self.version(), 0.0, 0, 0, 0.0)


make_sw = SW


def fuse_fn():
    return partial(fuse.fuse, engines=[Engine()])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--every", type=int, metavar="SECONDS", help="keep running, one pass every so many seconds")
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    check_local(cfg)
    while True:
        code = queue.one_pass(cfg, make_sw, fuse_fn, LOCK_PORT)
        if cfg["mail_dir"]:
            try:
                mail.run(Supabase(cfg["supabase_url"], read_secret(cfg)), cfg, mail.to_folder(cfg["mail_dir"]))
            except SupaError as err:
                print(f"no emails this pass: {err}")
        if not args.every:
            return code
        time.sleep(args.every)


if __name__ == "__main__":
    sys.exit(main())
