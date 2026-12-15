"""Every Qt helper object and prebuilt widget has an explicit Qt parent.

Unparented ``QObject``s and prebuilt ``QWidget``s are left to Python's cyclic
GC, which can run their Qt destructors mid-collection while Qt still uses them
(#176 ``CompareMode`` widgets, #184 ``ActionHold`` ``QActionGroup`` and guard).
"""

import ast
import gc
from pathlib import Path

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QAction, QActionGroup, QShortcut
from PySide6.QtWidgets import QApplication, QButtonGroup, QMenu, QWidget
from shiboken6 import isValid

from galley.app.main import create_main_window

_APP_DIR = Path(__file__).resolve().parents[2] / "src" / "galley" / "app"

# Qt classes whose constructor takes ``parent`` at a fixed positional index.
_FIXED_PARENT_ARG: dict[str, int] = {
    "QActionGroup": 0,
    "QButtonGroup": 0,
    "QTimer": 0,
    "QShortcut": 1,
}

# Qt classes with overloaded constructors: (parent), (title, parent), or
# (icon, title, parent).
_OVERLOADED_PARENT_CLASSES = frozenset({"QAction", "QMenu"})

# Qt types (plus every galley.* QObject subclass) that must have a Qt parent
# when instantiated inside MainWindow.
_OWNED_QT_TYPES = (
    QWidget,
    QActionGroup,
    QButtonGroup,
    QTimer,
    QShortcut,
    QAction,
    QMenu,
)


def _is_none_literal(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _is_str_literal(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def _keyword_arg(call: ast.Call, name: str) -> ast.AST | None:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


def find_unparented_qt_calls(app_dir: Path) -> list[str]:
    """Return ``file:line`` entries for Qt helper calls missing a non-None parent."""
    hits: list[str] = []
    for path in sorted(app_dir.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
                continue
            name = node.func.id
            parent_kw = _keyword_arg(node, "parent")
            if name in _FIXED_PARENT_ARG:
                idx = _FIXED_PARENT_ARG[name]
                parent_expr = (
                    parent_kw
                    if parent_kw is not None
                    else (node.args[idx] if len(node.args) > idx else None)
                )
                if parent_expr is None or _is_none_literal(parent_expr):
                    hits.append(f"{path.name}:{node.lineno} {name}()")
            elif name in _OVERLOADED_PARENT_CLASSES:
                if parent_kw is not None:
                    if _is_none_literal(parent_kw):
                        hits.append(f"{path.name}:{node.lineno} {name}()")
                elif not node.args:
                    hits.append(f"{path.name}:{node.lineno} {name}()")
                elif len(node.args) == 1 and (
                    _is_none_literal(node.args[0]) or _is_str_literal(node.args[0])
                ):
                    hits.append(f"{path.name}:{node.lineno} {name}()")
                elif _is_none_literal(node.args[-1]):
                    hits.append(f"{path.name}:{node.lineno} {name}()")
    return hits


def _is_tracked_object(obj: object) -> bool:
    if not isinstance(obj, QObject):
        return False
    return type(obj).__module__.startswith("galley.") or isinstance(
        obj, _OWNED_QT_TYPES
    )


def _live_orphans(before_ids: set[int], window: QObject) -> list[str]:
    orphans: list[str] = []
    for obj in gc.get_objects():
        if not _is_tracked_object(obj):
            continue
        if id(obj) in before_ids or obj is window:
            continue
        if not isValid(obj):
            continue
        if obj.parent() is None:
            name = obj.objectName()
            label = f"{type(obj).__name__}({name!r})" if name else type(obj).__name__
            orphans.append(label)
    return orphans


def _orphan_top_level_widgets(before_ids: set[int], window: QObject) -> list[str]:
    orphans: list[str] = []
    for widget in QApplication.topLevelWidgets():
        if id(widget) in before_ids or widget is window:
            continue
        if widget.parent() is None:
            name = widget.objectName()
            label = (
                f"{type(widget).__name__}({name!r})" if name else type(widget).__name__
            )
            orphans.append(label)
    return orphans


def test_qt_objects_pass_explicit_parent() -> None:
    hits = find_unparented_qt_calls(_APP_DIR)
    assert hits == [], (
        "Pass an explicit non-None Qt parent (such as self or window) so Qt "
        "owns the lifetime rather than Python's cyclic GC (#176, #184): "
        + ", ".join(hits)
    )


def test_scanner_catches_unparented_qt_calls(tmp_path: Path) -> None:
    (tmp_path / "sample.py").write_text(
        "def bad(self):\n"
        "    a = QActionGroup(None)\n"
        "    b = QTimer()\n"
        "    c = QButtonGroup()\n"
        "    d = QShortcut('Ctrl+K')\n"
        "    e = QAction('Run')\n"
        "    f = QMenu('Edit')\n"
        "def good(self):\n"
        "    a = QActionGroup(self)\n"
        "    b = QTimer(self)\n"
        "    c = QButtonGroup(self)\n"
        "    d = QShortcut('Ctrl+K', self)\n"
        "    e = QAction('Run', self)\n"
        "    f = QMenu('Edit', self)\n",
        encoding="utf-8",
    )
    hits = find_unparented_qt_calls(tmp_path)
    assert len(hits) == 6


def test_main_window_leaves_no_unparented_qobjects(qtbot) -> None:
    gc.collect()
    before_qobjects = {id(obj) for obj in gc.get_objects() if _is_tracked_object(obj)}
    before_top_level = {id(w) for w in QApplication.topLevelWidgets()}

    window = create_main_window()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)

    assert _orphan_top_level_widgets(before_top_level, window) == []
    assert _live_orphans(before_qobjects, window) == []

    window._input_pane.find_bar.open()
    window._actions.compare.trigger()
    qtbot.waitUntil(lambda: window._compare.is_on())

    assert _orphan_top_level_widgets(before_top_level, window) == []
    assert _live_orphans(before_qobjects, window) == []

    window._actions.compare.trigger()
    qtbot.waitUntil(lambda: not window._compare.is_on())

    assert _orphan_top_level_widgets(before_top_level, window) == []
    assert _live_orphans(before_qobjects, window) == []
