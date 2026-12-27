"""On the worker PC the default folders are the live ones: the orders, the keys, the StealthWriter
login. So no test may use them, also when it forgets to set its own."""
from pathlib import Path

import pytest

import worker

AS_SHIPPED = dict(worker.DEFAULTS)


@pytest.fixture(autouse=True)
def own_folders(tmp_path, monkeypatch):
    for name, value in AS_SHIPPED.items():
        if isinstance(value, str) and value.startswith(str(Path.home())):
            monkeypatch.setitem(worker.DEFAULTS, name, str(tmp_path / "home" / Path(value).name))
