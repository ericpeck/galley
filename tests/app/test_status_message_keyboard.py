"""The status-bar problem count works from the keyboard (#226).

Spec 5.7 calls it a link that opens the results panel, and section 11 asks
for full keyboard operation.
"""

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from galley.app.main import create_main_window
from galley.app.status_message import StatusMessage
from galley.app.theme import contrast_ratio

_CONTROL_EDGE_CONTRAST = 3.0


def _show(qtbot):
    window = create_main_window()
    qtbot.addWidget(window)
    window.resize(1600, 900)
    window.show()
    qtbot.waitExposed(window)
    window.activateWindow()
    return window


def _message(window) -> StatusMessage:
    message = window.findChild(StatusMessage, "statusMessage")
    assert isinstance(message, StatusMessage)
    return message


def _tab_stops(qtbot, window) -> list[str]:
    window._input_pane.editor.setFocus()
    qtbot.waitUntil(lambda: window.focusWidget() is window._input_pane.editor)
    start = window.focusWidget()
    seen: list[str] = []
    for _ in range(80):
        window.focusNextChild()
        QApplication.processEvents()
        current = window.focusWidget()
        if current is start:
            break
        seen.append(current.objectName())
    return seen


def test_a_clickable_message_is_a_tab_stop_after_the_last_pane_control(qtbot) -> None:
    window = _show(qtbot)
    window._status.set_problem_count(3)
    stops = _tab_stops(qtbot, window)
    assert stops.count("statusMessage") == 1
    # Cancel and Convert are hidden, so the Output footer's Options precedes it.
    assert stops[stops.index("statusMessage") - 1] == "outputOptionsButton"
    assert _message(window).focusPolicy() & Qt.FocusPolicy.TabFocus


def test_plain_status_text_is_not_a_tab_stop(qtbot) -> None:
    window = _show(qtbot)
    message = _message(window)
    window._status.set_problem_count(3)
    message.setFocus()
    window._status.set_state("Ready")
    assert not message.focusPolicy() & Qt.FocusPolicy.TabFocus
    assert not message.hasFocus()
    assert "statusMessage" not in _tab_stops(qtbot, window)


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space])
def test_the_activation_keys_do_what_a_click_does(qtbot, key) -> None:
    window = _show(qtbot)
    message = _message(window)
    window._status.set_problem_count(2)
    message.setFocus()
    qtbot.waitUntil(message.hasFocus)
    with qtbot.waitSignal(message.clicked, timeout=1000):
        QTest.keyClick(message, key)


def test_other_keys_do_not_activate_it(qtbot) -> None:
    window = _show(qtbot)
    message = _message(window)
    window._status.set_problem_count(2)
    message.setFocus()
    qtbot.waitUntil(message.hasFocus)
    heard: list[bool] = []
    message.clicked.connect(lambda: heard.append(True))
    QTest.keyClick(message, Qt.Key.Key_A)
    assert not heard


def test_return_opens_the_problems_pane(qtbot) -> None:
    window = _show(qtbot)
    message = _message(window)
    seen: list[bool] = []
    window._status.state_clicked.connect(lambda: seen.append(True))
    window._status.set_problem_count(2)
    message.setFocus()
    qtbot.waitUntil(message.hasFocus)
    QTest.keyClick(message, Qt.Key.Key_Return)
    assert seen == [True]


def test_the_accessible_name_says_what_the_link_does(qtbot) -> None:
    window = _show(qtbot)
    message = _message(window)
    window._status.set_problem_count(2)
    assert message.accessibleName() == "2 problems. Show problems."


def test_galley_installs_no_accessibility_factory() -> None:
    root = Path(__file__).resolve().parents[2] / "src" / "galley" / "app"
    offenders = [
        path.name
        for path in root.glob("*.py")
        if "installFactory" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_losing_link_status_with_focus_moves_focus_to_the_previous_stop(
    qtbot,
) -> None:
    window = _show(qtbot)
    message = _message(window)
    window._status.set_problem_count(2)
    message.setFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(message.hasFocus)
    window.focusPreviousChild()
    previous = window.focusWidget()
    message.setFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(message.hasFocus)
    assert previous is not message
    window._status.set_state("Ready")
    QApplication.processEvents()
    assert window.focusWidget() is previous


def _grab_pixels(widget: QWidget) -> dict[tuple[int, int], QColor]:
    image = widget.grab().toImage()
    return {
        (x, y): QColor(image.pixelColor(x, y))
        for x in range(image.width())
        for y in range(image.height())
    }


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_focus_shows_the_native_focus_rect_with_enough_contrast(
    qtbot, install_scheme, scheme: str
) -> None:
    window = _show(qtbot)
    install_scheme(scheme)
    message = _message(window)
    window._status.set_problem_count(2)
    window.activateWindow()
    QApplication.processEvents()
    other = window._input_pane.editor
    other.setFocus()
    qtbot.waitUntil(other.hasFocus)
    before = _grab_pixels(message)
    message.setFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(message.hasFocus)
    after = _grab_pixels(message)
    changed = [pos for pos in after if after[pos] != before[pos]]
    assert changed, "focus changed nothing on screen"
    assert QApplication.palette().window().color() == before[(0, 0)], scheme
    corner = before[(0, 0)]
    for pos in changed:
        edge = after[pos]
        assert contrast_ratio(edge, corner) >= _CONTROL_EDGE_CONTRAST, (
            scheme,
            pos,
            edge.name(),
            corner.name(),
        )
