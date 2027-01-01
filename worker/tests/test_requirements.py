"""worker/requirements.txt gives every package that gets installed one exact version.

Go-live and CI install from this file, and the worker that runs on it holds the API key
and the customers' texts. A package that is only needed by another one counts too:
without a version, pip takes the newest one of that day.
"""
import re
from importlib.metadata import requires

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from worker import ROOT

LINES = (ROOT / "worker" / "requirements.txt").read_text(encoding="utf-8").splitlines()


def needed_here(need, extras=()):
    """Does this PC need it? Some are only for Windows, or only for an extra such as pypdf[crypto]."""
    return need.marker is None or any(need.marker.evaluate({"extra": extra}) for extra in ("", *extras))


def exact(need):
    return [s.operator for s in need.specifier] == ["=="] and "*" not in str(need.specifier)


def test_every_package_has_an_exact_version():
    listed = [Requirement(line) for line in (re.sub(r"(^|\s)#.*", "", line).strip() for line in LINES) if line]
    listed = [need for need in listed if needed_here(need)]
    fixed = {canonicalize_name(need.name) for need in listed if exact(need)}
    todo, seen, loose = listed, set(), set()
    while todo:
        need = todo.pop()
        name = canonicalize_name(need.name)
        if name not in fixed:
            loose.add(name)
        if (name, *sorted(need.extras)) not in seen:
            seen.add((name, *sorted(need.extras)))
            todo += [n for n in map(Requirement, requires(need.name) or ()) if needed_here(n, need.extras)]
    assert sorted(loose) == []
