"""The Qt side of Open: the dialog settings, the document model, the reader.

Reading and decoding live in :mod:`galley.core.load`, and the words in
:mod:`galley.app.open_text`. This module remembers the last folder,
describes the file now in Input, and reads files off the UI thread.
"""

import threading
import weakref
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, Signal
from shiboken6 import isValid

from galley.app.problems_settings import problems_settings
from galley.core.load import LoadedDocument, LoadError, LoadErrorKind, read_document

LAST_DIR_KEY = "open/lastDir"
# Bill's wording (#135), with HTML added in slice 5 (#63). Every extension
# Open maps through the table, in table order.
OPEN_FILE_FILTER = (
    "JSON, YAML, XML, and HTML "
    "(*.json *.geojson *.yaml *.yml *.xml *.xsd *.xsl *.xslt *.svg *.xhtml"
    " *.html *.htm);;All Files (*)"
)
OPEN_DIALOG_CAPTION = "Open"
REPLACE_BUTTON = "Replace"
OPEN_WHILE_FORMATTING_TOOLTIP = "Wait for formatting to finish"
OPENED_STATUS_MS = 4000


@dataclass(frozen=True)
class InputDocument:
    """The file last opened into a source pane.

    ``opened_text`` is the text as loaded, for the unsaved-edits check.
    ``had_bom`` and ``newline`` keep the file's original encoding details
    for a later Save.
    """

    path: Path
    opened_text: str
    had_bom: bool
    newline: str


def input_needs_replace(current: str, document: InputDocument | None) -> bool:
    """Return True when opening would discard unsaved Input text.

    Empty Input, and Input that still matches the file last loaded, open
    without asking.
    """
    if current == "":
        return False
    return document is None or current != document.opened_text


def load_last_open_dir() -> str:
    """Return the last folder used by Open, or Documents, or home."""
    value = problems_settings().value(LAST_DIR_KEY, "")
    if isinstance(value, str) and value:
        directory = Path(value)
        if directory.is_dir():
            return str(directory)
    documents = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DocumentsLocation
    )
    if documents and Path(documents).is_dir():
        return documents
    return str(Path.home())


def save_last_open_dir(directory: Path) -> None:
    """Remember ``directory`` as the folder Open starts in next time."""
    if not directory.is_dir():
        return
    settings = problems_settings()
    settings.setValue(LAST_DIR_KEY, str(directory))
    settings.sync()


class FileReader(QObject):
    """Read files on daemon threads so the window keeps painting.

    Network drives and cloud placeholders can block a read. ``finished``
    carries the job number and a :class:`LoadedDocument` or a
    :class:`LoadError`, and goes out on the thread this reader lives on. The
    window ignores jobs it has moved past, which is how a cancelled read is
    dropped.

    The threads are not Qt's: Qt waits for its pool at exit, so a read that
    never returns would keep Galley running after the window closed. Python
    leaves a daemon thread behind at exit (#225, as for #114). A read that
    returns after its window is gone is dropped.
    """

    finished = Signal(int, object)

    def read(self, job: int, path: Path) -> None:
        # A weak reference, so a stuck read does not keep the window alive.
        threading.Thread(
            target=_read_and_report,
            args=(weakref.ref(self), job, path),
            name="Open read",
            daemon=True,
        ).start()


def _read_and_report(reader_ref: weakref.ref[FileReader], job: int, path: Path) -> None:
    result: LoadedDocument | LoadError
    try:
        result = read_document(path)
    except LoadError as exc:
        result = exc
    except Exception:
        # Any other failure still ends the job, so Open never hangs.
        result = LoadError(LoadErrorKind.OS_ERROR)
    reader = reader_ref()
    if reader is None or not isValid(reader):
        return
    try:
        reader.finished.emit(job, result)
    except RuntimeError:
        # The window closed while the file was being read.
        return
