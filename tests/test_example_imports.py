"""Guard against one tool's example generator leaking into another's tests."""

import ast
from pathlib import Path


def test_no_ambiguous_generator_imports():
    # Each of these names occurs in multiple examples/ directories. A bare
    # import would depend on collection order and Python's global module cache.
    tools = Path(__file__).resolve().parents[1] / "tools"
    names = {"make_data", "make_synthetic", "run_demo"}
    conflicts = []
    for path in sorted(tools.glob("*/tests/test_*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Import):
                modules = {name.name for name in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                modules = {node.module}
            else:
                continue
            if modules & names:
                conflicts.append(f"{path.relative_to(tools)}:{node.lineno}")
    assert not conflicts, f"Load examples by absolute file path instead: {conflicts}"
