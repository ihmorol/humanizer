"""Fusion engines: one adapter per agent CLI behind one interface (base.Engine).

Only engines that meet the contract C1 to C7 are here (G4.2). Codex and OpenCode are
candidates, not built until Plan 4, Task 0 clears them.
"""
from worker.engines.base import (Engine, EngineError, EngineLimit, EnginesPaused, FuseError,
                                 Usage)

NAMES = ("claude",)


def get(name, cfg):
    """The adapter for an engine name, set up from the worker config."""
    if name == "claude":
        from worker.engines.claude import Claude, denied
        return Claude(cmd=cfg["claude_cmd"], timeout=cfg["claude_timeout_s"], deny=denied(cfg))
    raise ValueError(f"unknown fusion engine: {name!r} (known: {', '.join(NAMES)})")


__all__ = ["Engine", "EngineError", "EngineLimit", "EnginesPaused", "FuseError", "NAMES", "Usage", "get"]
