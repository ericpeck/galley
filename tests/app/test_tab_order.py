"""The Tab order follows the spec's section 6, in both directions (#226).

Section 6: toolbar, Input tab strip, Input editor, Input footer, splitter
rail, Output tab strip, Output editor, Output footer, status bar actions.
"""

from PySide6.QtWidgets import QApplication, QToolButton, QWidget

from galley.app.main import create_main_window

_NORMAL_AFTER_TOOLBAR = [
    "inputFormat",
    "inputEditor",
    "footerPasteButton",
    "clearButton",
    "resetSplitButton",
    "outputFormat",
    "outputEditor",
    "outputOptionsButton",
    "outputCopyButton",
    "cancelButton",
    "convertPythonButton",
]


def _show(qtbot):
    window = create_main_window()
    qtbot.addWidget(window)
    window.resize(1600, 900)
    window.show()
    qtbot.waitExposed(window)
    window.activateWindow()
    return window


def _name(widget: QWidget) -> str:
    return widget.objectName() or widget.accessibleName() or type(widget).__name__


def _first_toolbar_control(window) -> QWidget:
    for button in window._toolbar.findChildren(QToolButton):
        if button.defaultAction() is window._actions.paste:
            return button
    raise AssertionError("no Paste button")


def _walk(qtbot, window, *, forward: bool) -> list[str]:
    """Names of every Tab stop, starting at the first toolbar control."""
    start = _first_toolbar_control(window)
    start.setFocus()
    qtbot.waitUntil(lambda: window.focusWidget() is start, timeout=5000)
    seen = [window.focusWidget()]
    for _ in range(80):
        if forward:
            window.focusNextChild()
        else:
            window.focusPreviousChild()
        QApplication.processEvents()
        current = window.focusWidget()
        if current is start:
            break
        seen.append(current)
    else:
        raise AssertionError("focus never came back to the start")
    return [_name(widget) for widget in seen]


def _ready(window) -> None:
    window._input_pane.editor.setPlainText('{"a": 1}')
    window._output_pane.editor.setPlainText('{\n  "a": 1\n}\n')
    # Reset split is a Tab stop once the panes are off an even split.
    window._splitter.handle(1).reset_button.setEnabled(True)
    window._status._cancel.show()
    window._status._convert.show()
    QApplication.processEvents()


def test_tab_follows_the_spec_order(qtbot) -> None:
    window = _show(qtbot)
    _ready(window)
    names = _walk(qtbot, window, forward=True)
    assert names[-len(_NORMAL_AFTER_TOOLBAR) :] == _NORMAL_AFTER_TOOLBAR
    toolbar = names[: -len(_NORMAL_AFTER_TOOLBAR)]
    assert toolbar[-1] == "formatButton"


def test_shift_tab_is_the_exact_reverse(qtbot) -> None:
    window = _show(qtbot)
    _ready(window)
    forward = _walk(qtbot, window, forward=True)
    backward = _walk(qtbot, window, forward=False)
    assert backward == [forward[0], *reversed(forward[1:])]
    assert backward[1 : 1 + len(_NORMAL_AFTER_TOOLBAR)] == list(
        reversed(_NORMAL_AFTER_TOOLBAR)
    )


def test_the_order_survives_a_compare_round_trip(qtbot) -> None:
    window = _show(qtbot)
    _ready(window)
    window._actions.compare.trigger()
    QApplication.processEvents()
    window._actions.compare.trigger()
    QApplication.processEvents()
    window._splitter.handle(1).reset_button.setEnabled(True)
    names = _walk(qtbot, window, forward=True)
    assert names[-len(_NORMAL_AFTER_TOOLBAR) :] == _NORMAL_AFTER_TOOLBAR


def test_an_open_find_bar_sits_between_its_tab_strip_and_editor(qtbot) -> None:
    window = _show(qtbot)
    _ready(window)
    window._input_pane.find_bar.open()
    QApplication.processEvents()
    names = _walk(qtbot, window, forward=True)
    start = names.index("inputFormat")
    end = names.index("inputEditor")
    assert names[start + 1 : end][0] == "inputFindField"
    assert names[start + 1 : end][-1] == "inputFindClose"
    assert names[end + 1] == "footerPasteButton"


def test_an_open_problems_list_leads_to_the_input_editor(qtbot) -> None:
    window = _show(qtbot)
    _ready(window)
    window._input_pane.editor.setPlainText('{"a": 1,}')
    window._actions.format.trigger()
    qtbot.waitUntil(lambda: not window._formatting, timeout=15_000)
    qtbot.waitUntil(lambda: window._problems_pane.isVisible(), timeout=5000)
    names = _walk(qtbot, window, forward=True)
    assert names[names.index("inputEditor") - 1] == "problemsList"
    assert names.index("inputFormat") < names.index("problemsList")
    window.shutdown_parse_worker()
