"""Fusion engines: one adapter per agent CLI behind one interface (base.Engine).

Only engines that meet the contract C1 to C7 are here (G4.2). Codex and OpenCode are
candidates, not built until Plan 4, Task 0 clears them.
"""
from worker import close_file, secret_path
from worker.engines.base import (Engine, EngineBlocked, EngineError, EngineLimit, EnginesPaused,
                                 EngineUnavailable, FuseError, Usage)

NAMES = ("claude",)
SETTINGS = ("cmd", "timeout_s", "model")
# Who sees the text an engine fuses. The privacy page must name each one before its
# engine passes parity (G2.4); web/tests/legal.test.ts checks it against parity.json.
PROVIDERS = {"claude": "Anthropic"}


def validate(cfg, where="config"):
    """Refuse an unknown engine name or engine setting (G10.5). A model change is a new
    engine entry that must pass parity first, never a fallback setting (G8.3)."""
    chain = cfg["fusion_engines"]
    if not isinstance(chain, list) or not chain:
        raise ValueError(f"{where}: fusion_engines must list at least one engine")
    for name in [*chain, *cfg["engines"]]:
        if name not in NAMES:
            raise ValueError(f"{where}: unknown fusion engine: {name} (known: {', '.join(NAMES)})")
    for name, table in cfg["engines"].items():
        unknown = sorted(set(table) - set(SETTINGS))
        if unknown:
            raise ValueError(f"{where}: unknown settings in [engines.{name}]: {', '.join(unknown)}")


def settings(name, cfg):
    """An engine's settings: its [engines.<name>] table over the defaults. For Claude the
    defaults are the older claude_cmd and claude_timeout_s, so old config files still load."""
    table = dict(cfg.get("engines", {}).get(name, {}))
    if name == "claude":
        table.setdefault("cmd", cfg["claude_cmd"])
        table.setdefault("timeout_s", cfg["claude_timeout_s"])
    table.setdefault("model", "")
    return table


def get(name, cfg):
    """The adapter for an engine name, set up from the worker config."""
    if name == "claude":
        from worker.engines.claude import Claude, denied
        s, key_file = settings(name, cfg), secret_path(cfg, "anthropic_key_file", "Anthropic API key")
        if key_file.is_file():
            close_file(key_file, "Anthropic API key")
        return Claude(cmd=s["cmd"], timeout=s["timeout_s"], deny=denied(cfg), model=s["model"], key_file=key_file)
    raise ValueError(f"unknown fusion engine: {name!r} (known: {', '.join(NAMES)})")


__all__ = ["NAMES", "PROVIDERS", "SETTINGS", "Engine", "EngineBlocked", "EngineError", "EngineLimit", "EnginesPaused",
           "EngineUnavailable", "FuseError", "Usage", "get", "settings", "validate"]
