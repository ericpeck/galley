"""Format finishing and Cancel are announced once, with the status text (#226)."""

from PySide6.QtWidgets import QLabel

from galley.app.editor import CodeEditor
from galley.app.main import create_main_window
from galley.app.main_window import CANCELLED_MESSAGE
from galley.app.parse_session import ParseSession

_WAIT_MS = 15_000


def _show(qtbot):
    window = create_main_window()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    return window


def _listen(monkeypatch, window) -> list[str]:
    heard: list[str] = []
    announce = window._status.announce
    monkeypatch.setattr(
        window._status, "announce", lambda text: (heard.append(text), announce(text))
    )
    return heard


def _status_text(window) -> str:
    label = window.findChild(QLabel, "statusMessage")
    assert isinstance(label, QLabel)
    return label.text()


def _input(window) -> CodeEditor:
    editor = window.findChild(CodeEditor, "inputEditor")
    assert isinstance(editor, CodeEditor)
    return editor


def test_format_complete_is_announced_once(qtbot, monkeypatch) -> None:
    window = _show(qtbot)
    heard = _listen(monkeypatch, window)
    _input(window).setPlainText('{"a": 1}')
    window._actions.format.trigger()
    qtbot.waitUntil(lambda: not window._formatting, timeout=_WAIT_MS)
    status = _status_text(window)
    assert status
    assert heard == [status]
    window.shutdown_parse_worker()


def test_format_with_errors_is_announced_once(qtbot, monkeypatch) -> None:
    window = _show(qtbot)
    heard = _listen(monkeypatch, window)
    _input(window).setPlainText('{"a": 1,}')
    window._actions.format.trigger()
    qtbot.waitUntil(lambda: not window._formatting, timeout=_WAIT_MS)
    assert len(heard) == 1
    assert heard[0].startswith(("1 problem", "2 problems"))
    window.shutdown_parse_worker()


def test_minify_complete_is_announced_once(qtbot, monkeypatch) -> None:
    window = _show(qtbot)
    heard = _listen(monkeypatch, window)
    _input(window).setPlainText('{"a": 1}')
    window._actions.minify.trigger()
    qtbot.waitUntil(lambda: not window._formatting, timeout=_WAIT_MS)
    assert heard == [_status_text(window)]
    window.shutdown_parse_worker()


def test_cancel_is_announced_once(qtbot, monkeypatch) -> None:
    window = _show(qtbot)
    monkeypatch.setattr(ParseSession, "active_job_id", property(lambda _self: 1))
    window._session.submit = lambda *_args, **_kwargs: None  # type: ignore[method-assign]
    heard = _listen(monkeypatch, window)
    _input(window).setPlainText('{"a": 1}')
    window._actions.format.trigger()
    assert window._formatting
    window._cancel_format()
    assert not window._formatting
    assert _status_text(window) == CANCELLED_MESSAGE
    assert heard == [CANCELLED_MESSAGE]
    window.shutdown_parse_worker()
