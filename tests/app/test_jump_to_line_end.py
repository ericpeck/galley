"""A problem with a line and no column jumps to the end of its line (#143)."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QComboBox

from galley.app.editor import CodeEditor
from galley.app.main import create_main_window
from galley.app.problems_pane import ProblemsPane
from galley.app.status_message import StatusMessage


def _show_problem(qtbot, text: str, source: str, line: int):
    """Format ``text`` and return the window, editor, pane and the row for ``line``."""
    window = create_main_window()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    editor = window.findChild(CodeEditor, "inputEditor")
    picker = window.findChild(QComboBox, "inputFormat")
    pane = window.findChild(ProblemsPane, "problemsPane")
    status = window.findChild(StatusMessage, "statusMessage")
    assert isinstance(editor, CodeEditor)
    assert isinstance(picker, QComboBox)
    assert isinstance(pane, ProblemsPane)
    assert isinstance(status, StatusMessage)
    picker.setCurrentText(source)
    editor.setPlainText(text)
    format_action = [a for a in window.findChildren(QAction) if a.text() == "Format"]
    assert len(format_action) == 1
    format_action[0].trigger()
    qtbot.waitUntil(lambda: status.text() == "1 problem", timeout=15000)
    qtbot.waitUntil(lambda: pane.isVisible() and pane.lines() == [line], timeout=15000)
    row = pane.list_widget().itemWidget(pane.list_widget().item(0))
    assert row is not None
    return window, editor, pane, row


def _assert_at_end_of(editor: CodeEditor, line: int) -> None:
    cursor = editor.textCursor()
    assert cursor.blockNumber() == line - 1
    assert cursor.atBlockEnd()
    assert editor.cursor_place() == (line, len(cursor.block().text()) + 1)


@pytest.mark.parametrize(
    ("source", "text", "line"),
    [
        ("XML", '<?xml version="1.0"?>\n<!-- fake note -->', 2),
        ("XML", "<r>\n<![CDATA[fake\ntext", 3),
        ("YAML", "name: Pat Example\nlist: [a, b\n\n", 2),
        ("YAML", 'note: "fake text\n', 1),
        ("YAML", "note: 'fake\n  text\n", 2),
    ],
    ids=[
        "xml-no-root",
        "xml-cdata",
        "yaml-flow-sequence",
        "yaml-quote",
        "yaml-quote-2",
    ],
)
def test_a_click_on_a_no_column_row_lands_at_the_end_of_its_line(
    qtbot, source: str, text: str, line: int
) -> None:
    _window, editor, _pane, row = _show_problem(qtbot, text, source, line)
    qtbot.mouseClick(row, Qt.MouseButton.LeftButton)
    _assert_at_end_of(editor, line)


def test_return_on_a_no_column_row_lands_at_the_end_of_its_line(qtbot) -> None:
    _window, editor, pane, _row = _show_problem(
        qtbot, 'name: Pat Example\nnote: "fake\n', "YAML", 2
    )
    pane.list_widget().setFocus()
    pane.list_widget().setCurrentRow(0)
    qtbot.keyClick(pane.list_widget(), Qt.Key.Key_Return)
    _assert_at_end_of(editor, 2)


def test_next_problem_lands_at_the_end_of_a_no_column_line(qtbot) -> None:
    window, editor, _pane, _row = _show_problem(
        qtbot, "name: Pat Example\nlist: [a, b\n\n", "YAML", 2
    )
    editor.reveal_line(1)
    qtbot.keyClick(editor, Qt.Key.Key_F8)
    _assert_at_end_of(editor, 2)
    del window


def test_no_column_and_a_line_past_the_last_line_is_the_end_of_the_last_line(
    qtbot,
) -> None:
    _window, editor, pane, _row = _show_problem(
        qtbot, 'name: Pat Example\nnote: "fake\n', "YAML", 2
    )
    editor.setPlainText("name: fake\nlast line")
    pane.jump_requested.emit(99, 0)
    _assert_at_end_of(editor, 2)


# Pins: a jump with a real column is unchanged.


def test_a_real_column_still_jumps_to_that_column(qtbot) -> None:
    _window, editor, _pane, row = _show_problem(
        qtbot, "name: Pat Example\nnote: a: b\n", "YAML", 2
    )
    qtbot.mouseClick(row, Qt.MouseButton.LeftButton)
    assert editor.cursor_place() == (2, 8)


def test_a_column_past_the_end_of_the_line_goes_to_the_line_end(qtbot) -> None:
    _window, editor, pane, _row = _show_problem(
        qtbot, "name: Pat Example\nnote: a: b\n", "YAML", 2
    )
    pane.jump_requested.emit(1, 99)
    assert editor.cursor_place() == (1, len("name: Pat Example") + 1)


def test_a_line_past_the_last_line_with_a_column_uses_the_last_line(qtbot) -> None:
    _window, editor, pane, _row = _show_problem(
        qtbot, "name: Pat Example\nnote: a: b\n", "YAML", 2
    )
    pane.jump_requested.emit(99, 3)
    last = editor.document().lastBlock()
    assert editor.textCursor().blockNumber() == last.blockNumber()
    assert editor.textCursor().positionInBlock() == min(2, len(last.text()))


def test_columns_count_astral_characters_and_tabs_as_one(qtbot) -> None:
    _window, editor, pane, _row = _show_problem(
        qtbot, "name: Pat Example\nnote: a: b\n", "YAML", 2
    )
    editor.setPlainText("\U0001f600\tz: fake\n")
    pane.jump_requested.emit(1, 3)
    assert editor.cursor_place() == (1, 3)
    assert editor.textCursor().position() == 3
    pane.jump_requested.emit(1, 1)
    assert editor.cursor_place() == (1, 1)
