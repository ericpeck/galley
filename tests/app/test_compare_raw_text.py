"""Compare reads both sides as typed (#240).

A no-break space (U+00A0) is not a space and a line separator (U+2028) is
not a line break. ``toPlainText()`` turns them into those, so Compare reads
through ``CodeEditor.raw_text()`` like the rest of the app.

Qt shows U+2028 as a visual line break inside one block. Block numbers, the
diff's line numbers and the change markers all count blocks, so they agree.
"""

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication
from tests.app.compare_inline import inline_compare as inline_compare
from tests.app.compare_inline import inline_format as inline_format

from galley.app.changes_pane import ChangesPane, ChangesState
from galley.app.editor import CHANGE_MARKERS, CodeEditor
from galley.app.main import create_main_window
from galley.core.compare_report import ChangeRow

# Fake data only.
_NBSP = "\u00a0"
_LS = "\u2028"
_WAIT_MS = 5_000


def _show(qtbot):
    window = create_main_window()
    qtbot.addWidget(window)
    window.resize(1400, 800)
    window.show()
    qtbot.waitExposed(window)
    return window


def _action(window, text: str) -> QAction:
    matches = [item for item in window.findChildren(QAction) if item.text() == text]
    assert len(matches) == 1, text
    return matches[0]


def _editor(window, name: str) -> CodeEditor:
    editor = window.findChild(CodeEditor, name)
    assert isinstance(editor, CodeEditor), name
    return editor


def _changes(window) -> ChangesPane:
    pane = window.findChild(ChangesPane, "changesPage")
    assert isinstance(pane, ChangesPane)
    return pane


def _compare(qtbot, window, left: str, right: str) -> None:
    editor = _editor(window, "inputEditor")
    editor.setFocus()
    editor.setPlainText("")
    editor.insertPlainText(left)
    _action(window, "Compare").trigger()
    QApplication.clipboard().setText(right)
    _action(window, "Paste").trigger()
    qtbot.waitUntil(lambda: not window._compare.is_running(), timeout=_WAIT_MS)


def _rows(window) -> list[ChangeRow]:
    model = _changes(window).model()
    rows = [model.row_at(index) for index in range(model.count())]
    return [row for row in rows if isinstance(row, ChangeRow)]


def test_a_no_break_space_differs_from_a_space_on_either_side(
    qtbot, inline_compare
) -> None:
    plain = '{\n  "name": "north east",\n  "id": 1\n}\n'
    no_break = plain.replace("north east", f"north{_NBSP}east")
    for left, right in ((plain, no_break), (no_break, plain)):
        window = _show(qtbot)
        _compare(qtbot, window, left, right)
        assert _changes(window).state() == ChangesState.ROWS
        assert _changes(window).count() == 1
        assert window._status.counts_text() == "1 difference"
        assert [(row.left_line, row.right_line) for row in _rows(window)] == [(2, 2)]


def test_the_same_no_break_space_on_both_sides_is_no_difference(
    qtbot, inline_compare
) -> None:
    text = f'{{\n  "name": "north{_NBSP}east"\n}}\n'
    window = _show(qtbot)
    _compare(qtbot, window, text, text)
    assert _changes(window).state() == ChangesState.NO_DIFFERENCES
    assert window._status.counts_text() == "No differences"


def test_a_line_separator_in_a_string_is_not_a_line_break(
    qtbot, inline_compare
) -> None:
    left = f'{{\n  "a": "x{_LS}y",\n  "b": 1\n}}\n'
    right = '{\n  "a": "x y",\n  "b": 2\n}\n'
    window = _show(qtbot)
    _compare(qtbot, window, left, right)
    left_editor = _editor(window, "inputEditor")
    right_editor = _editor(window, "rightEditor")
    # Qt keeps U+2028 inside one block, so Left has the same blocks as Right.
    assert left_editor.blockCount() == right_editor.blockCount() == 5
    assert _changes(window).count() == 2
    assert window._status.counts_text() == "2 differences"
    rows = _rows(window)
    assert [(row.left_line, row.right_line) for row in rows] == [(2, 2), (3, 3)]
    for editor in (left_editor, right_editor):
        assert sorted(editor.line_markers(CHANGE_MARKERS)) == [2, 3]
    block = left_editor.document().findBlockByNumber(2)
    assert block.text().strip() == '"b": 1'
    block = left_editor.document().findBlockByNumber(1)
    assert _LS in block.text()


def test_a_line_separator_is_the_only_difference_from_a_space(
    qtbot, inline_compare
) -> None:
    left = f'{{\n  "a": "x{_LS}y"\n}}\n'
    right = '{\n  "a": "x y"\n}\n'
    window = _show(qtbot)
    _compare(qtbot, window, left, right)
    assert _changes(window).count() == 1
    assert [(row.left_line, row.right_line) for row in _rows(window)] == [(2, 2)]
    assert sorted(_editor(window, "inputEditor").line_markers(CHANGE_MARKERS)) == [2]


def test_format_sends_and_keeps_both_characters(
    qtbot, inline_compare, inline_format
) -> None:
    left = f'{{"a":"x{_NBSP}y","b":"p{_LS}q"}}'
    right = f"name: north{_NBSP}east\n"
    window = _show(qtbot)
    _compare(qtbot, window, left, right)
    _action(window, "Format").trigger()
    qtbot.waitUntil(lambda: len(inline_format.sent) == 2, timeout=_WAIT_MS)
    qtbot.waitUntil(lambda: not window._compare.is_running(), timeout=_WAIT_MS)
    left_job, right_job = inline_format.sent
    assert left_job.text == left
    assert right_job.text == right
    assert f'"x{_NBSP}y"' in _editor(window, "inputEditor").raw_text()
    assert f"north{_NBSP}east" in _editor(window, "rightEditor").raw_text()
    # The formatted sides compare as themselves.
    last = inline_compare.sent[-1]
    assert last.left_text == _editor(window, "inputEditor").raw_text()
    assert last.right_text == _editor(window, "rightEditor").raw_text()
