"""Quitting never waits on an Open whose read is stuck (#225).

Open reads on a thread of its own, so a read that never returns (a FIFO with
no writer, a share that stopped answering) must not keep the process alive
after the window is gone, as the Open Recent checks do not (#114).
"""

import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from PySide6.QtCore import QThreadPool
from shiboken6 import isValid

from galley.app import open_file
from galley.app.main import create_main_window
from galley.app.main_window import MainWindow

_QUIT_TIMEOUT_S = 30
# A hang guard so a failing test never leaves a blocked read behind.
_GUARD_S = 20

_QUIT_WITH_A_STUCK_OPEN = """
import sys

from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QApplication

settings_dir, fifo = sys.argv[1], sys.argv[2]
app = QApplication([])
QSettings.setPath(
    QSettings.Format.IniFormat, QSettings.Scope.UserScope, settings_dir
)

from pathlib import Path

from galley.app.main import create_main_window

window = create_main_window()
window.show()
window.open_path(Path(fifo))


def quit_while_reading():
    print("open started", flush=True)
    window.close()
    app.quit()


# Long enough for the read to be inside the open call of the FIFO.
QTimer.singleShot(300, quit_while_reading)
app.exec()
print("event loop done", flush=True)
"""


@pytest.mark.skipif(sys.platform == "win32", reason="needs mkfifo")
def test_quitting_does_not_wait_on_a_read_stuck_on_a_fifo(tmp_path: Path) -> None:
    fifo = tmp_path / "stuck.json"
    os.mkfifo(fifo)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    process = subprocess.Popen(
        [sys.executable, "-c", _QUIT_WITH_A_STUCK_OPEN, str(tmp_path), str(fifo)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        try:
            stdout, stderr = process.communicate(timeout=_QUIT_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            pytest.fail(
                f"Galley was still exiting {_QUIT_TIMEOUT_S} s after quit "
                "with an Open stuck reading a FIFO"
            )
    finally:
        # Never leave a stuck process behind.
        if process.poll() is None:
            process.kill()
        process.communicate()
    assert process.returncode == 0, stderr
    assert stdout.splitlines() == ["open started", "event loop done"]


def test_a_stuck_read_does_not_hold_the_thread_pool(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    """The global pool is what Qt waits on at exit, so no read may run in it."""
    started = threading.Event()
    release = threading.Event()
    returned = threading.Event()
    reader_threads: list[threading.Thread] = []

    def stuck_read(path: Path):
        reader_threads.append(threading.current_thread())
        started.set()
        try:
            release.wait(_GUARD_S)
        finally:
            returned.set()
        raise OSError("released")

    monkeypatch.setattr(open_file, "read_document", stuck_read)
    window = create_main_window()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    try:
        window.open_path(tmp_path / "stuck.json")
        qtbot.waitUntil(started.is_set)
        assert reader_threads[0] is not threading.main_thread()

        window.close()
        assert QThreadPool.globalInstance().activeThreadCount() == 0
    finally:
        release.set()
        if started.is_set():
            assert returned.wait(_GUARD_S)
        qtbot.waitUntil(lambda: QThreadPool.globalInstance().activeThreadCount() == 0)


def test_a_read_that_returns_after_the_window_is_gone_is_dropped(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    started = threading.Event()
    release = threading.Event()
    done = threading.Event()
    errors: list[BaseException] = []

    def note(args: threading.ExceptHookArgs) -> None:
        errors.append(args.exc_value or RuntimeError("thread failed"))

    monkeypatch.setattr(threading, "excepthook", note)
    path = tmp_path / "late.json"
    path.write_text("{}", encoding="utf-8")
    real_read = open_file.read_document

    def late_read(target: Path):
        started.set()
        release.wait(_GUARD_S)
        try:
            return real_read(target)
        finally:
            done.set()

    monkeypatch.setattr(open_file, "read_document", late_read)
    window = create_main_window()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    window.open_path(path)
    qtbot.waitUntil(started.is_set)

    window.close()
    window.deleteLater()
    qtbot.waitUntil(lambda: not isValid(window))
    release.set()
    assert done.wait(_GUARD_S)
    qtbot.wait(100)

    assert errors == []
    assert threading.excepthook is note


def test_opening_a_normal_file_still_delivers_on_the_ui_thread(
    qtbot, tmp_path: Path
) -> None:
    path = tmp_path / "ok.json"
    path.write_text('{"a": 1}', encoding="utf-8")
    window: MainWindow = create_main_window()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    delivered: list[threading.Thread] = []
    real = window._on_file_read

    def spy(job: int, result: object) -> None:
        delivered.append(threading.current_thread())
        real(job, result)

    window._reader.finished.disconnect()
    window._reader.finished.connect(spy)
    window.open_path(path)
    qtbot.waitUntil(lambda: bool(delivered))
    assert delivered == [threading.main_thread()]
