"""The toolbar's Find button is checked exactly while a find bar is open (#226).

Spec 5.1 is about the toolbar button only, so the shared Find action is not
checkable and the Edit menu shows no check mark.
"""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible, QAction, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QToolButton

from galley.app.main import create_main_window


def _show(qtbot):
    window = create_main_window()
    qtbot.addWidget(window)
    window.resize(1600, 900)
    window.show()
    qtbot.waitExposed(window)
    window.activateWindow()
    window._input_pane.editor.setPlainText('{"a": 1}')
    return window


def _find_button(window) -> QToolButton:
    for button in window._toolbar.findChildren(QToolButton):
        if button.defaultAction() is window._actions.find:
            return button
    raise AssertionError("no Find button")


def _checked(window) -> bool:
    return _find_button(window).isChecked()


def test_the_action_is_not_checkable_but_the_button_is(qtbot) -> None:
    window = _show(qtbot)
    assert not window._actions.find.isCheckable()
    button = _find_button(window)
    assert button.isCheckable()
    assert not button.isChecked()


def test_the_edit_menu_item_is_not_checkable(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    for menu in window.menuBar().findChildren(QMenu):
        for item in menu.actions():
            if item.text() == "Find…":
                assert not item.isCheckable()
                assert not item.isChecked()


def test_the_shortcut_is_registered_once_and_works(qtbot) -> None:
    window = _show(qtbot)
    holders = [
        item
        for item in window.findChildren(QAction)
        if item.shortcut() == QKeySequence(QKeySequence.StandardKey.Find)
    ]
    assert holders == [window._actions.find]
    window._input_pane.editor.setFocus()
    qtbot.waitUntil(window._input_pane.editor.hasFocus, timeout=2000)
    combo = QKeySequence(QKeySequence.StandardKey.Find)[0]
    qtbot.keyClick(window._input_pane.editor, combo.key(), combo.keyboardModifiers())
    assert window._input_pane.find_bar.is_open()
    assert _checked(window)


def test_the_overflow_menu_lists_find_without_a_check_mark(qtbot) -> None:
    window = _show(qtbot)
    window.setMinimumSize(300, 300)
    window.resize(300, 700)
    window._actions.find.trigger()
    overflow = window._toolbar.findChild(QToolButton, "toolbarOverflow")
    assert overflow is not None
    qtbot.waitUntil(overflow.isVisible, timeout=3000)
    found = [item for item in overflow.menu().actions() if item.text() == "Find…"]
    assert len(found) == 1
    assert not found[0].isCheckable()
    assert not found[0].isChecked()


def test_triggering_find_opens_the_bar_and_checks_the_action(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    assert window._input_pane.find_bar.is_open()
    assert _checked(window)


def test_triggering_find_again_keeps_the_bar_open_and_checked(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    window._actions.find.trigger()
    assert window._input_pane.find_bar.is_open()
    assert _checked(window)
    button = _find_button(window)
    button.click()
    assert window._input_pane.find_bar.is_open()
    assert _checked(window)


def test_escape_unchecks_it(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    qtbot.keyClick(window._input_pane.find_bar.field, Qt.Key.Key_Escape)
    assert not window._input_pane.find_bar.is_open()
    assert not _checked(window)


def test_the_bars_close_button_unchecks_it(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    window._input_pane.find_bar.close_button.click()
    assert not _checked(window)


def test_find_and_replace_checks_it(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find_replace.trigger()
    assert _checked(window)
    window._input_pane.find_bar.close_bar()
    assert not _checked(window)


def test_find_next_with_a_query_opens_the_bar_and_checks_it(qtbot) -> None:
    window = _show(qtbot)
    bar = window._input_pane.find_bar
    bar.field.setText("a")
    window._actions.find_next.trigger()
    assert bar.is_open()
    assert _checked(window)


def test_it_stays_checked_until_every_bar_is_closed(qtbot) -> None:
    window = _show(qtbot)
    window._input_pane.find_bar.open()
    window._output_pane.find_bar.open()
    assert _checked(window)
    window._input_pane.find_bar.close_bar()
    assert _checked(window)
    window._output_pane.find_bar.close_bar()
    assert not _checked(window)


def test_compare_mode_switches_follow_the_open_bar(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    assert _checked(window)
    window._actions.compare.trigger()
    QApplication.processEvents()
    assert not _checked(window)
    window._compare.find_bar().open()
    assert _checked(window)
    window._actions.compare.trigger()
    QApplication.processEvents()
    assert not _checked(window)


def test_a_screen_reader_gets_the_checked_state(qtbot) -> None:
    window = _show(qtbot)
    button = _find_button(window)
    interface = QAccessible.queryAccessibleInterface(button)
    assert interface is not None
    assert not interface.state().checked
    window._actions.find.trigger()
    interface = QAccessible.queryAccessibleInterface(button)
    assert interface is not None
    assert interface.state().checked


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_button_looks_pressed_while_the_bar_is_open(
    qtbot, install_scheme, scheme: str
) -> None:
    window = _show(qtbot)
    install_scheme(scheme)
    button = _find_button(window)
    QTest.qWait(50)
    closed = button.grab().toImage()
    window._actions.find.trigger()
    QTest.qWait(50)
    window._input_pane.editor.setFocus()
    assert button.isChecked()
    opened = button.grab().toImage()
    assert opened != closed
