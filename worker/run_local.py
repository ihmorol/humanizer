"""Humanize one document end to end on this machine.

    python -m worker.run_local input.docx --job ~/humanizer-jobs/test-1

Needs worker/config.toml (copy config.example.toml), a StealthWriter login
(python -m worker.sw_driver --login) and Claude Code. Run the same command
again after a stop: finished steps are skipped.
"""
import argparse
import json
from pathlib import Path

from worker import load_config, private_folder
from worker.budget import Budget, BudgetPause
from worker.fuse import FuseError, check_job, fuser
from worker.pipeline import process
from worker.sw_driver import StealthWriter


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", type=Path)
    ap.add_argument("--job", type=Path, required=True)
    ap.add_argument("--config", type=Path)
    args = ap.parse_args()
    cfg = load_config(args.config) if args.config else load_config()
    try:
        check_job(args.job)  # before any StealthWriter scan is spent
    except FuseError as err:
        ap.error(f"--job: {err}")
    try:
        fuse_fn = fuser(cfg)
    except FuseError as err:
        ap.error(str(err))
    try:
        private_folder(args.job)
        Budget(args.job).check()  # before the browser opens
        with StealthWriter(args.job, cfg["browser_profile"], headless=cfg["headless"]) as sw:
            report = process(args.job, args.input, sw, fuse_fn, cfg)
    except BudgetPause as err:
        ap.exit(1, f"{err}. To go on with a new budget, delete {args.job / 'budget.json'}\n")
    print(json.dumps(report, indent=1))
    print(f"-> {args.job / 'result.docx'}")


if __name__ == "__main__":
    main()
