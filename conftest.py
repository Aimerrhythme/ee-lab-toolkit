"""Give each tool its own copy of duplicated example modules during pytest.

Many tools ship ``examples/make_data.py`` (also ``make_synthetic.py`` and
``run_demo.py``). Tests prepend that directory to ``sys.path`` and import the
basename (``from make_data import ...``). Python then stores the module in
``sys.modules`` under that basename. A single ``pytest`` process at the repo
root therefore keeps the first file it imported — historically
``tools/bearing-envelope-spectrum/examples/make_data.py`` — and later tools
either fail collection (``cannot import name 'synthetic_rows'/'main'/'FS'``)
or assert against another tool's series.

The hook below, installed before collection, resolves those duplicated
basenames from the importing file's tool (``examples/`` before ``python/``)
and loads that file even when another copy is already cached. New tools can
keep the usual names. Demo scripts are unchanged: they do not load this
conftest, so ``python examples/run_demo.py`` still uses ordinary imports.
"""

from __future__ import annotations

import builtins
import importlib
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / "tools"
# Recorded at load time so a test can monkeypatch ``__file__`` (see
# el-image-loader-aug) without making the next import look like a different file.
ORIGIN = "_ee_lab_toolkit_origin"
_LOADING: set[str] = set()


def _colliding_names() -> frozenset[str]:
    counts: dict[str, int] = {}
    for folder in ("examples", "python"):
        for path in TOOLS.glob(f"*/{folder}/*.py"):
            if path.name == "__init__.py":
                continue
            counts[path.stem] = counts.get(path.stem, 0) + 1
    return frozenset(stem for stem, count in counts.items() if count > 1)


COLLIDING = _colliding_names()


def _tool_dir(path: Path) -> Path | None:
    try:
        relative = path.resolve().relative_to(TOOLS)
    except ValueError:
        return None
    if len(relative.parts) < 2:
        return None
    tool = TOOLS / relative.parts[0]
    return tool if tool.is_dir() else None


def _target_for_file(path: Path, name: str) -> Path | None:
    """Return this tool's copy of ``name``, or None when the caller is outside a tool.

    Tests insert ``python/`` and then ``examples/``, so ``examples/`` wins when
    both exist. A caller that already lives next to the file (``run_demo.py``
    importing ``make_data.py`` in the same directory) uses that neighbor first.
    """
    tool = _tool_dir(path)
    if tool is None:
        return None
    caller_dir = path.resolve().parent
    candidates: list[Path] = []
    if caller_dir in (tool / "examples", tool / "python"):
        candidates.append(caller_dir / f"{name}.py")
    candidates.append(tool / "examples" / f"{name}.py")
    candidates.append(tool / "python" / f"{name}.py")
    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if candidate.is_file():
            return resolved
    return None


def _resolve(globals_dict, name: str) -> Path | None:
    if globals_dict:
        raw = globals_dict.get("__file__")
        if raw:
            found = _target_for_file(Path(raw), name)
            if found is not None:
                return found
    frame = sys._getframe()
    for _ in range(40):
        frame = frame.f_back
        if frame is None:
            return None
        globs = frame.f_globals
        if not globs:
            continue
        raw = globs.get("__file__")
        if not raw:
            continue
        found = _target_for_file(Path(raw), name)
        if found is not None:
            return found
    return None


def _origin(module: object) -> Path | None:
    raw = getattr(module, ORIGIN, None) or getattr(module, "__file__", None)
    if not raw:
        return None
    return Path(raw).resolve()


def _same(module: object, target: Path) -> bool:
    origin = _origin(module)
    return origin is not None and origin == target


def _drop(name: str) -> None:
    prefix = name + "."
    for key in list(sys.modules):
        if key == name or key.startswith(prefix):
            del sys.modules[key]


def _load(name: str, target: Path):
    spec = importlib.util.spec_from_file_location(name, target)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name} from {target}")
    module = importlib.util.module_from_spec(spec)
    setattr(module, ORIGIN, str(target))
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return module


def _consider(name: object, level: int) -> bool:
    return (
        level == 0
        and isinstance(name, str)
        and name in COLLIDING
        and name not in _LOADING
    )


_real_import = builtins.__import__
_real_import_module = importlib.import_module


def _isolated_import(name, globals=None, locals=None, fromlist=(), level=0):
    if not _consider(name, level):
        return _real_import(name, globals, locals, fromlist, level)
    target = _resolve(globals, name)
    if target is None:
        return _real_import(name, globals, locals, fromlist, level)
    cached = sys.modules.get(name)
    if cached is not None and _same(cached, target):
        return cached
    _drop(name)
    _LOADING.add(name)
    try:
        return _load(name, target)
    finally:
        _LOADING.discard(name)


def _isolated_import_module(name, package=None):
    if package is not None or not _consider(name, 0):
        return _real_import_module(name, package)
    target = _resolve(None, name)
    if target is None:
        return _real_import_module(name, package)
    cached = sys.modules.get(name)
    if cached is not None and _same(cached, target):
        return cached
    _drop(name)
    _LOADING.add(name)
    try:
        return _load(name, target)
    finally:
        _LOADING.discard(name)


def _install() -> None:
    if getattr(builtins.__import__, "_ee_lab_toolkit_isolated", False):
        return
    _isolated_import._ee_lab_toolkit_isolated = True  # type: ignore[attr-defined]
    builtins.__import__ = _isolated_import
    importlib.import_module = _isolated_import_module


_install()
