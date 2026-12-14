"""Humanizer worker.

Importing this package puts the stealth-humanizer scripts on sys.path and
switches them to plain-text mode (business prose, where $ is money). Child
processes, including Claude Code, inherit the switch.
"""
import os
import shutil
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / ".claude" / "skills" / "stealth-humanizer"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
os.environ.setdefault("STEALTH_PLAIN", "1")

DEFAULTS = {
    "copies": 5,
    "target_human": 90,
    "max_rounds": 3,
    "chunk_target": 900,
    "chunk_max": 1000,
    "browser_profile": str(Path.home() / ".humanizer" / "sw-profile"),
    "headless": False,
    "claude_cmd": [shutil.which("claude") or "claude"],
    "claude_timeout_s": 1800,
}


def load_config(path=ROOT / "worker" / "config.toml"):
    cfg = dict(DEFAULTS)
    path = Path(path)
    if path.exists():
        cfg.update(tomllib.loads(path.read_text(encoding="utf-8")))
    return cfg
