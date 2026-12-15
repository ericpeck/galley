"""Find is checked exactly while a find bar is open (#226, spec 5.1)."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QToolButton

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


def test_find_is_checkable_and_starts_unchecked(qtbot) -> None:
    window = _show(qtbot)
    assert window._actions.find.isCheckable()
    assert not window._actions.find.isChecked()


def test_triggering_find_opens_the_bar_and_checks_the_action(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    assert window._input_pane.find_bar.is_open()
    assert window._actions.find.isChecked()


def test_triggering_find_again_keeps_the_bar_open_and_checked(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    window._actions.find.trigger()
    assert window._input_pane.find_bar.is_open()
    assert window._actions.find.isChecked()
    button = _find_button(window)
    button.click()
    assert window._input_pane.find_bar.is_open()
    assert window._actions.find.isChecked()


def test_escape_unchecks_it(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    qtbot.keyClick(window._input_pane.find_bar.field, Qt.Key.Key_Escape)
    assert not window._input_pane.find_bar.is_open()
    assert not window._actions.find.isChecked()


def test_the_bars_close_button_unchecks_it(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    window._input_pane.find_bar.close_button.click()
    assert not window._actions.find.isChecked()


def test_find_and_replace_checks_it(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find_replace.trigger()
    assert window._actions.find.isChecked()
    window._input_pane.find_bar.close_bar()
    assert not window._actions.find.isChecked()


def test_find_next_with_a_query_opens_the_bar_and_checks_it(qtbot) -> None:
    window = _show(qtbot)
    bar = window._input_pane.find_bar
    bar.field.setText("a")
    window._actions.find_next.trigger()
    assert bar.is_open()
    assert window._actions.find.isChecked()


def test_it_stays_checked_until_every_bar_is_closed(qtbot) -> None:
    window = _show(qtbot)
    window._input_pane.find_bar.open()
    window._output_pane.find_bar.open()
    assert window._actions.find.isChecked()
    window._input_pane.find_bar.close_bar()
    assert window._actions.find.isChecked()
    window._output_pane.find_bar.close_bar()
    assert not window._actions.find.isChecked()


def test_compare_mode_switches_follow_the_open_bar(qtbot) -> None:
    window = _show(qtbot)
    window._actions.find.trigger()
    assert window._actions.find.isChecked()
    window._actions.compare.trigger()
    QApplication.processEvents()
    assert not window._actions.find.isChecked()
    window._compare.find_bar().open()
    assert window._actions.find.isChecked()
    window._actions.compare.trigger()
    QApplication.processEvents()
    assert not window._actions.find.isChecked()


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
    opened = button.grab().toImage()
    assert opened != closed
