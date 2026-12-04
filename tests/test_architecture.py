"""
tests/test_architecture.py – Tests for module-level architectural constraints.

These tests scan the actual source code (as text) to enforce import rules.
They do not execute the code – they look for import statements.
"""

import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent


def _python_files(package: str) -> list[Path]:
    """Return all .py files under the given package folder recursively."""
    folder = PROJECT_ROOT / package
    return [p for p in folder.rglob("*.py") if "__pycache__" not in p.parts]


def _imports_from(source_path: Path, forbidden_module: str) -> bool:
    """Return True if the file contains an import of forbidden_module.

    Uses AST parsing so string contents in docstrings don't count.
    """
    source = source_path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=str(source_path))
    except SyntaxError:
        return False   # broken file; other tests will catch it

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == forbidden_module or alias.name.startswith(forbidden_module + "."):
                    return True
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == forbidden_module or module.startswith(forbidden_module + "."):
                return True
    return False


def test_engine_does_not_import_pygame():
    """No file under engine/ may import pygame, gui, or display."""
    forbidden = ["pygame", "gui", "display"]
    offenders = []
    for f in _python_files("engine"):
        for mod in forbidden:
            if _imports_from(f, mod):
                offenders.append(f"{f.name} -> {mod}")
    assert not offenders, f"engine/ files have forbidden imports: {offenders}"


def test_ai_does_not_import_pygame():
    """No file under ai/ may import pygame."""
    offenders = [
        f.name for f in _python_files("ai") if _imports_from(f, "pygame")
    ]
    assert not offenders, f"ai/ files import pygame: {offenders}"


def test_engine_does_not_import_ai():
    """engine/ must not import from ai/."""
    offenders = [
        f.name for f in _python_files("engine") if _imports_from(f, "ai")
    ]
    assert not offenders, f"engine/ files import ai: {offenders}"


def test_engine_does_not_import_gui():
    """engine/ must not import from gui/."""
    offenders = [
        f.name for f in _python_files("engine") if _imports_from(f, "gui")
    ]
    assert not offenders, f"engine/ files import gui: {offenders}"


def test_gui_pure_modules_do_not_import_pygame():
    """gui/animation.py, gui/layout.py, gui/ghost_face.py, gui/input_tracker.py, and gui/phases.py must not import pygame."""
    pure_files = [
        PROJECT_ROOT / "gui" / "animation.py",
        PROJECT_ROOT / "gui" / "layout.py",
        PROJECT_ROOT / "gui" / "ghost_face.py",
        PROJECT_ROOT / "gui" / "input_tracker.py",
        PROJECT_ROOT / "gui" / "phases.py",
    ]
    offenders = [
        f.name for f in pure_files if f.exists() and _imports_from(f, "pygame")
    ]
    assert not offenders, f"gui pure modules import pygame: {offenders}"
