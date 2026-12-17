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
    "supabase_url": "",
    "secret_key_file": str(Path.home() / ".humanizer" / "supabase_secret_key"),
    "jobs_dir": str(Path.home() / "humanizer-jobs"),  # outside the project: Claude may not write there
    "retention_days": 14,
}


def load_config(path=ROOT / "worker" / "config.toml"):
    cfg = dict(DEFAULTS)
    path = Path(path)
    if path.exists():
        extra = tomllib.loads(path.read_text(encoding="utf-8"))
        unknown = sorted(set(extra) - set(DEFAULTS))
        if unknown:
            raise ValueError(f"{path.name}: unknown settings: {', '.join(unknown)}")
        cfg.update(extra)
    return cfg


def read_secret(cfg):
    """The Supabase secret key, from a file outside the project folder. Never from the
    environment: Claude Code runs in this folder during fusion and inherits it."""
    path = Path(cfg["secret_key_file"]).expanduser().resolve()
    if path.is_relative_to(ROOT):
        raise ValueError(f"{path} is inside the project folder: keep the secret key outside it")
    if not path.is_file():
        raise ValueError(f"no Supabase secret key at {path}")
    key = path.read_text(encoding="utf-8").strip()
    if not key:
        raise ValueError(f"{path} is empty")
    return key
