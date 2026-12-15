"""Which files a drag carries (#86).

A dropped file opens through ``MainWindow.open_path``. A drag with no local
file or folder in it, such as selected text, is left to the editor's own drop.

A drag is judged from its URLs alone: asking the disk whether a path is a
folder could stall the window on a share that is asleep (#225). A dropped
folder is taken like a file, and Open's read answers that it is a folder.
"""

from pathlib import Path

from PySide6.QtCore import QMimeData


def dropped_paths(mime: QMimeData | None) -> list[Path]:
    """The local files and folders in ``mime``, in drag order.

    Web links are skipped. No path is checked on disk.
    """
    if mime is None or not mime.hasUrls():
        return []
    return [
        Path(url.toLocalFile())
        for url in mime.urls()
        if url.isLocalFile() and url.toLocalFile()
    ]
