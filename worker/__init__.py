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
    "claude_cmd": [shutil.which("claude") or "claude"],  # older name of [engines.claude] cmd
    "claude_timeout_s": 1800,                            # older name of [engines.claude] timeout_s
    "fusion_engines": ["claude"],  # the order to try; only engines that passed parity (G8.2, G9.1)
    "engine_cooldown_minutes": 60,  # a limited engine rests this long, unless it says when it resets
    "max_fuse_calls_per_chunk": 6,  # 3 rounds, each with one retry (G8.5)
    "max_scans_per_order": 0,  # 0: max_rounds for each chunk, and one spare for each
    "engines": {},  # per engine: [engines.<name>] cmd, timeout_s, model
    "supabase_url": "",
    "secret_key_file": str(Path.home() / ".humanizer" / "supabase_secret_key"),
    "anthropic_key_file": str(Path.home() / ".humanizer" / "anthropic_api_key"),  # no such file: Claude's own login
    "jobs_dir": str(Path.home() / "humanizer-jobs"),  # outside the project: Claude may not write there
    "retention_days": 14,
    # Emails (python -m worker.mail). Off until smtp_user or mail_dir is set.
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "smtp_user": "",
    "smtp_password_file": str(Path.home() / ".humanizer" / "smtp_password"),
    "mail_from": "",  # default: smtp_user
    "operator_email": "",
    "site_url": "",
    "mail_dir": "",  # write .eml files here instead of sending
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
        from worker.engines import validate
        validate(cfg, path.name)
    return cfg


def secret_path(cfg, setting, what):
    """Where a secret is kept. Never inside the project folder: that one goes to git."""
    path = Path(cfg[setting]).expanduser().resolve()
    if path.is_relative_to(ROOT):
        raise ValueError(f"{path} is inside the project folder: keep the {what} outside it")
    return path


def read_secret(cfg, setting="secret_key_file", what="Supabase secret key"):
    """A secret, from a file outside the project folder. Never from the environment: every
    program the worker starts inherits that (G3.1)."""
    path = secret_path(cfg, setting, what)
    if not path.is_file():
        raise ValueError(f"no {what} at {path}")
    key = path.read_text(encoding="utf-8").strip()
    if not key:
        raise ValueError(f"{path} is empty")
    return key
