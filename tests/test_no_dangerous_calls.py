# SPDX-License-Identifier: GPL-3.0-or-later
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
FORBIDDEN_CALLS = {"eval", "exec"}
FORBIDDEN_MODULES = {"pickle", "marshal", "shelve"}


def _violations():
    found = []
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", None)
                if name in FORBIDDEN_CALLS:
                    found.append(f"{path.name}: {name}()")
                for kw in node.keywords:
                    if kw.arg == "shell" and getattr(kw.value, "value", None) is True:
                        found.append(f"{path.name}: shell=True")
            if isinstance(node, ast.Import):
                found += [
                    f"{path.name}: import {a.name}"
                    for a in node.names
                    if a.name in FORBIDDEN_MODULES
                ]
            if isinstance(node, ast.ImportFrom) and node.module in FORBIDDEN_MODULES:
                found.append(f"{path.name}: from {node.module}")
    return found


def test_no_dangerous_calls_in_src():
    assert SRC.is_dir()
    assert _violations() == []
