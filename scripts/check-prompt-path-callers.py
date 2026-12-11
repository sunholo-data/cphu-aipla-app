#!/usr/bin/env python3
"""Dead-code guard for the tutor prompt path (1.1.171 M3).

Design: docs/design/aipla/v2.1.0-extension/tutor-prompt-coherence.md (§3)

Scans top-level functions and classes in ``backend/adk/``, ``backend/skills/``,
and ``backend/frameworks/``, plus prompt preamble files in
``backend/skills/preambles/``, and fails if any symbol or preamble file has
zero references in non-test backend code (unless listed in
``scripts/prompt-path-unused-allowlist.txt`` with a reason).

A test is NOT a call site.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
SCAN_DIRS = (
    BACKEND_DIR / "adk",
    BACKEND_DIR / "skills",
    BACKEND_DIR / "frameworks",
)
PREAMBLES_DIR = BACKEND_DIR / "skills" / "preambles"
ALLOWLIST_PATH = REPO_ROOT / "scripts" / "prompt-path-unused-allowlist.txt"


def _load_allowlist(path: Path) -> set[str]:
    if not path.exists():
        return set()
    entries: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        clean = line.split("#", 1)[0].strip()
        if clean:
            entries.add(clean)
    return entries


def _is_test_path(p: Path) -> bool:
    parts = set(p.parts)
    return "tests" in parts or p.name.startswith("test_")


def _prod_py_files(root: Path) -> list[Path]:
    return [
        p
        for p in root.rglob("*.py")
        if not _is_test_path(p) and ".venv" not in p.parts and "__pycache__" not in p.parts
    ]


def _collect_definitions(scan_dirs: tuple[Path, ...]) -> list[tuple[str, str]]:
    """Return ``[(rel_path:symbol, symbol)]`` for public top-level defs/classes."""
    defs: list[tuple[str, str]] = []
    for base in scan_dirs:
        if not base.exists():
            continue
        for py in sorted(base.rglob("*.py")):
            if _is_test_path(py) or py.name == "__init__.py":
                continue
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            rel = py.relative_to(REPO_ROOT).as_posix()
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    if node.name.startswith("_"):
                        continue
                    # Route handlers / callbacks registered via decorator count as used.
                    if node.decorator_list:
                        continue
                    defs.append((f"{rel}:{node.name}", node.name))
    return defs


def _collect_identifier_uses(files: list[Path]) -> dict[str, set[Path]]:
    """Map every referenced identifier (Name / Attribute / ImportFrom) to files using it."""
    uses: dict[str, set[Path]] = {}
    for py in files:
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                uses.setdefault(node.id, set()).add(py)
            elif isinstance(node, ast.Attribute):
                uses.setdefault(node.attr, set()).add(py)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    uses.setdefault(alias.name, set()).add(py)
    return uses


def find_unused(
    *,
    backend_dir: Path = BACKEND_DIR,
    scan_dirs: tuple[Path, ...] = SCAN_DIRS,
    preambles_dir: Path = PREAMBLES_DIR,
    allowlist: set[str] | None = None,
) -> list[str]:
    """Return list of unused symbols and unreferenced preamble files."""
    allowed = allowlist if allowlist is not None else _load_allowlist(ALLOWLIST_PATH)
    prod_files = _prod_py_files(backend_dir)
    uses = _collect_identifier_uses(prod_files)
    prod_corpus = "\n".join(p.read_text(encoding="utf-8") for p in prod_files)

    unused: list[str] = []
    for key, name in _collect_definitions(scan_dirs):
        if key in allowed or name in allowed:
            continue
        def_path = REPO_ROOT / key.split(":", 1)[0]
        callers = uses.get(name, set()) - {def_path}
        if not callers:
            unused.append(key)

    if preambles_dir.exists():
        for md in sorted(preambles_dir.glob("*.md")):
            rel = md.relative_to(REPO_ROOT).as_posix()
            if rel in allowed or md.name in allowed:
                continue
            if md.name not in prod_corpus:
                unused.append(rel)

    return unused


def main() -> int:
    unused = find_unused()
    if unused:
        print("Unused prompt-path symbols or preamble files (no non-test callers):")
        for item in unused:
            print(f"  - {item}")
        return 1
    print("OK: all prompt-path symbols and preamble files have production callers.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
