"""Every QLabel and QMessageBox in galley.app sets an explicit text format.

Qt's default ``AutoText`` sniffs strings for HTML tags and silently swallows
tags such as ``<div>``, ``<p>``, and ``<b>`` (the #148 review bug in Problems
rows). ``PlainLabel`` makes ``PlainText`` the default for labels, and every
``QMessageBox`` sets ``setTextFormat(...)`` explicitly.
"""

import ast
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMessageBox

from galley.app.changes_pane import ChangesPane
from galley.app.main import create_main_window
from galley.app.problem_text import DisplayProblem
from galley.app.problems_pane import ProblemsPane
from galley.app.status_message import StatusMessage

_APP_DIR = Path(__file__).resolve().parents[2] / "src" / "galley" / "app"

# Labels that intentionally render escaped HTML (html.escape in main_window.py).
_ALLOWED_RICH_TEXT_LABELS = frozenset({"editingCaption"})
_ALLOWED_RAW_QLABEL_SITES: dict[tuple[str, str], int] = {
    ("plain_label.py", "PlainLabel"): 1,
    ("main_window.py", "_build_caption"): 1,
}


def _find_raw_qlabel_sites(app_dir: Path) -> list[tuple[str, str, int]]:
    """Return ``(filename, owner, lineno)`` for QLabel calls or subclasses."""
    hits: list[tuple[str, str, int]] = []
    for path in sorted(app_dir.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        _walk_qlabel(tree, path.name, "<module>", hits)
    return hits


def _walk_qlabel(
    node: ast.AST,
    filename: str,
    owner: str,
    hits: list[tuple[str, str, int]],
) -> None:
    if isinstance(node, ast.ClassDef):
        for base in node.bases:
            if isinstance(base, ast.Name) and base.id == "QLabel":
                hits.append((filename, node.name, node.lineno))
        for child in node.body:
            _walk_qlabel(child, filename, node.name, hits)
        return
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for child in node.body:
            _walk_qlabel(child, filename, node.name, hits)
        return
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "QLabel"
    ):
        hits.append((filename, owner, node.lineno))
    for child in ast.iter_child_nodes(node):
        _walk_qlabel(child, filename, owner, hits)


def _find_message_boxes_without_text_format(app_dir: Path) -> list[str]:
    """Return functions that construct QMessageBox without calling setTextFormat."""
    missing: list[str] = []
    for path in sorted(app_dir.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            box_lines = [
                child.lineno
                for child in ast.walk(node)
                if isinstance(child, ast.Call)
                and isinstance(child.func, ast.Name)
                and child.func.id == "QMessageBox"
            ]
            if not box_lines:
                continue
            has_format = any(
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Attribute)
                and child.func.attr == "setTextFormat"
                for child in ast.walk(node)
            )
            if not has_format:
                missing.append(f"{path.name}:{box_lines[0]} ({node.name})")
    return missing


def _show(qtbot):
    window = create_main_window()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    return window


def _label_id(label: QLabel) -> str:
    return label.objectName() or f"{type(label).__name__}({label.text()!r})"


def _unexpected_text_formats(root) -> list[str]:
    bad: list[str] = []
    for label in root.findChildren(QLabel):
        fmt = label.textFormat()
        if fmt == Qt.TextFormat.PlainText:
            continue
        if (
            fmt == Qt.TextFormat.RichText
            and label.objectName() in _ALLOWED_RICH_TEXT_LABELS
        ):
            continue
        bad.append(f"{_label_id(label)}={fmt.name}")
    return bad


def test_app_uses_plain_label_instead_of_raw_qlabel() -> None:
    counts: dict[tuple[str, str], int] = {}
    locations: dict[tuple[str, str], list[int]] = {}
    for filename, owner, lineno in _find_raw_qlabel_sites(_APP_DIR):
        key = (filename, owner)
        counts[key] = counts.get(key, 0) + 1
        locations.setdefault(key, []).append(lineno)

    unexpected = [
        f"{filename}:{lineno} ({owner})"
        for (filename, owner), lines in sorted(locations.items())
        if counts[(filename, owner)]
        > _ALLOWED_RAW_QLABEL_SITES.get((filename, owner), 0)
        for lineno in lines
    ]
    assert unexpected == [], (
        "Use PlainLabel from galley.app.plain_label instead of QLabel so Qt "
        "never defaults to AutoText HTML sniffing (PR #148). If RichText is "
        "needed, escape dynamic text with html.escape, call "
        "setTextFormat(Qt.TextFormat.RichText), and allowlist the site: "
        + ", ".join(unexpected)
    )
    assert counts == _ALLOWED_RAW_QLABEL_SITES


def test_app_message_boxes_set_explicit_text_format() -> None:
    missing = _find_message_boxes_without_text_format(_APP_DIR)
    assert missing == [], (
        "Every QMessageBox must call setTextFormat(Qt.TextFormat.PlainText) "
        "(or RichText with html.escape for intentional HTML dialogs) so Qt "
        "never defaults to AutoText: " + ", ".join(missing)
    )


def test_no_label_in_main_window_uses_auto_text(qtbot) -> None:
    window = _show(qtbot)
    window._problems_pane.set_problems(
        (
            DisplayProblem(
                lineno=1,
                colno=1,
                message="<div> opened on line 1 is never closed.",
                accessible=(
                    "Error, Line 1, Col 1. <div> opened on line 1 is never closed."
                ),
                code="html_unclosed",
            ),
            DisplayProblem(
                lineno=0,
                colno=0,
                message="Stopped checking after <div>.",
                accessible="Stopped checking after <div>.",
                code="json_stopped",
            ),
        )
    )
    window._actions.compare.trigger()
    window._input_pane.find_bar.open()
    qtbot.waitUntil(lambda: window._compare.is_on())

    bad = _unexpected_text_formats(window)
    assert bad == [], (
        "QLabel(s) still use AutoText or unallowlisted RichText; "
        "use PlainLabel or setTextFormat(Qt.TextFormat.PlainText) so Qt never "
        "parses tags like <div> or <b> as HTML: " + ", ".join(bad)
    )


def test_status_message_renders_html_tags_literally(qtbot) -> None:
    window = _show(qtbot)
    status = window.findChild(StatusMessage, "statusMessage")
    assert isinstance(status, StatusMessage)
    assert status.textFormat() == Qt.TextFormat.PlainText

    plain = "Opened draft.json"
    tagged = "Opened <b>draft</b>.json"
    status.show_text(plain)
    plain_width = status.sizeHint().width()
    status.show_text(tagged)
    tagged_width = status.sizeHint().width()

    assert status.displayed_text() == tagged
    assert tagged_width > plain_width


def test_problems_pane_rows_and_notes_use_plain_text(qtbot) -> None:
    pane = ProblemsPane()
    qtbot.addWidget(pane)
    pane.set_problems(
        (
            DisplayProblem(
                lineno=1,
                colno=1,
                message="<div> opened on line 1 is never closed.",
                accessible=(
                    "Error, Line 1, Col 1. <div> opened on line 1 is never closed."
                ),
                code="html_unclosed",
            ),
            DisplayProblem(
                lineno=0,
                colno=0,
                message="Stopped checking after <div>.",
                accessible="Stopped checking after <div>.",
                code="json_stopped",
            ),
        )
    )
    assert _unexpected_text_formats(pane) == []


def test_changes_pane_labels_use_plain_text(qtbot) -> None:
    pane = ChangesPane()
    qtbot.addWidget(pane)
    pane.show_errors()
    assert _unexpected_text_formats(pane) == []


def test_size_warning_message_boxes_use_plain_text(qtbot) -> None:
    window = _show(qtbot)
    window._open_size_warning("{}", 3_000_000)
    box = window._size_warning
    assert isinstance(box, QMessageBox)
    try:
        assert box.textFormat() == Qt.TextFormat.PlainText
    finally:
        box.reject()

    window._compare._ask_size("{}", "{}")
    compare_box = window._compare._size_box
    assert isinstance(compare_box, QMessageBox)
    try:
        assert compare_box.textFormat() == Qt.TextFormat.PlainText
    finally:
        compare_box.reject()
