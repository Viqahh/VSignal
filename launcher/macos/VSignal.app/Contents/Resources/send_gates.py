"""Print every static send gate of a runtime, and refuse what cannot be established.

Each gate has one canonical source file. Its value is read from the source and
must equal the value the imported module holds; a missing, repeated, computed or
differing definition, or a second definition elsewhere, is a refusal (exit 2).
"""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path

GATES = {
    "DEMO_SEND_AUTHORIZED": ("app.platform.demo_bridge", bool),
    "DEMO_SMOKE_SEND_REVIEW_ID": ("app.platform.demo_bridge", str),
    "DEMO_UAT_SEND_REVIEW_ID": ("app.platform.demo_bridge", str),
    "MOBILE_SEND_AUTHORIZED": ("app.platform.alerts", bool),
    "HOST_DEMO_COMMAND_AUTHORIZED": ("mt5.demo_terminal", bool),
    "HOST_DEMO_SMOKE_REVIEW_ID": ("mt5.demo_terminal", str),
    "HOST_DEMO_UAT_REVIEW_ID": ("mt5.demo_terminal", str),
    "HOST_MOBILE_SEND_AUTHORIZED": ("mt5.demo_terminal", bool),
}
# A second, separate executor with a gate of the same name: it must always be off.
ALWAYS_OFF = {"DEMO_SEND_AUTHORIZED": "app.local_gold_mt5_exec"}
# Read-only capture switches, set by the launcher per process: shown, never a send gate.
SHOWN = ("REAL_CAPTURE_AUTHORIZED", "REAL_ACCOUNT_EXPORT_AUTHORIZED")


class Refused(RuntimeError):
    pass


def assignments(tree: ast.AST):
    """(name, value node or None) for everything that binds or rebinds a name or attribute."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign | ast.NamedExpr):
            targets, value = [node.target], node.value
        elif isinstance(node, ast.AugAssign):
            targets, value = [node.target], None
        else:
            continue
        for target in targets:
            for item in ast.walk(target):
                if isinstance(item, ast.Name):
                    yield item.id, value if item is target else None
                elif isinstance(item, ast.Attribute):
                    yield item.attr, None


def read(runtime: Path) -> dict[str, object]:
    roots = {"app": runtime / "services/engine", "mt5": runtime}

    def source(module: str) -> Path:
        return roots[module.split(".")[0]] / f"{module.replace('.', '/')}.py"

    found: dict[str, list] = {name: [] for name in GATES}
    for package, base in roots.items():
        for path in sorted((base / package).rglob("*.py")):
            for name, value in assignments(ast.parse(path.read_text(), str(path))):
                if name in found:
                    found[name].append((path, value))
    values = {}
    for name, (module, kind) in GATES.items():
        if name in ALWAYS_OFF:
            off = [node for path, node in found[name] if path == source(ALWAYS_OFF[name])]
            found[name] = [item for item in found[name] if item[0] != source(ALWAYS_OFF[name])]
            if len(off) != 1 or not isinstance(off[0], ast.Constant) or off[0].value is not False:
                raise Refused(f"{name} must be False in {ALWAYS_OFF[name]}")
        if len(found[name]) != 1 or found[name][0][0] != source(module):
            raise Refused(f"{name} is not defined exactly once in {module}")
        node = found[name][0][1]
        if not isinstance(node, ast.Constant) or type(node.value) is not kind:
            raise Refused(f"{name} is not a literal {kind.__name__}")
        if getattr(importlib.import_module(module), name) != node.value:
            raise Refused(f"{name} differs between source and runtime")
        values[name] = node.value
    agent = importlib.import_module("mt5.vsignal_agent")
    return values | {name: getattr(agent, name) for name in SHOWN}


def main(argv: list[str]) -> int:
    try:
        for name, value in read(Path(argv[0])).items():
            print(f"{name}={value!r}")
    except Exception as failure:  # noqa: BLE001 - anything unestablished is a refusal
        print(f"REFUSED: {failure}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
