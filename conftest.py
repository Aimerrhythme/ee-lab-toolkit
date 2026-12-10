"""Drop the cached ``make_data`` module around collection and each test.

Several tools keep a generator at ``examples/make_data.py``. A root-level
``pytest`` imports every test module in one process, so ``import make_data``
keeps the first file in ``sys.modules`` and later tools fail or read the wrong
generator. New tests should still load that file with ``importlib`` under a
unique module name; this hook only keeps the older imports from colliding.
"""

from __future__ import annotations

import sys


def _drop_make_data() -> None:
    sys.modules.pop("make_data", None)


def pytest_collectstart(collector) -> None:  # noqa: ARG001
    _drop_make_data()


def pytest_runtest_setup(item) -> None:  # noqa: ARG001
    _drop_make_data()
