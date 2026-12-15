"""Status bar built from fixed slots.

Left to right:

- **spinner:** the busy spinner, which sits before the state text.
- **check:** a check mark before a "Valid JSON." state, in the state
  text's color. Any other state hides it.
- **state:** the status message. A problem count opens the Problems pane.
  Text too long for the slot is elided, with the full text in its tooltip.
- **counts:** a short tally such as ``5 differences``.
- **progress:** the write progress bar and Cancel.
- **convert:** the Convert from Python button, after a Format that found
  Python's ``True``, ``None``, a tuple or single quotes (#195 B9).
- **info:** permanent facts on the right. Today that is the format
  direction; the cursor position joins it later.

The state slot stretches. Counts and info reserve the width of their widest
expected text, so no slot moves another when its text changes. A slot with
nothing to show is hidden and takes no space.
"""

from enum import Enum, auto

from PySide6.QtCore import QEvent, QRect, Qt, Signal
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent, QFont
from PySide6.QtWidgets import QProgressBar, QPushButton, QStatusBar, QWidget

from galley.app.fonts import ui_font
from galley.app.icons import toolbar_icon
from galley.app.plain_label import PlainLabel
from galley.app.status_message import StatusMessage
from galley.app.style import muted_text_style, progress_style, status_bar_style
from galley.core.formats import FORMAT_LABELS

SPINNER_WIDTH_PX = 80
PROGRESS_WIDTH_PX = 160
STATUS_FONT_PX = 13
CHECK_ICON_PX = 16
SPINNER_ACCESSIBLE_NAME = "Formatting"
PROGRESS_ACCESSIBLE_NAME = "Formatting progress"
# Bill's B9 button (#195). It runs Convert from Python at once, so it has
# no "…" until the 6i–6l preview dialog lands.
CONVERT_TEXT = "Convert from Python"
CONVERT_TOOLTIP = "Convert this Python dictionary to JSON or YAML"

# The widest text each slot expects. The slot reserves that width up front.
COUNTS_RESERVE = ("99999 differences",)
_FORMAT_NAMES = (*FORMAT_LABELS, "Python")
INFO_RESERVE = (
    *(f"{left} → {right}" for left in _FORMAT_NAMES for right in _FORMAT_NAMES),
    "Ln 99999, Col 999",
)


class Busy(Enum):
    """What the spinner and progress slots show."""

    IDLE = auto()
    SPINNER = auto()
    PROGRESS = auto()


class ReservedLabel(PlainLabel):
    """Left-aligned text slot at least as wide as its widest expected text.

    The reserve follows font and style changes. Text wider than the
    reserve still widens the slot.
    """

    def __init__(self, reserve: tuple[str, ...], parent: QWidget | None = None) -> None:
        super().__init__("", parent)
        self._reserve = reserve
        self._reserve_width()

    def reserved_width(self) -> int:
        metrics = self.fontMetrics()
        widest = 0
        for text in self._reserve:
            bounds = metrics.boundingRect(QRect(), Qt.TextFlag.TextSingleLine, text)
            widest = max(widest, bounds.width(), metrics.horizontalAdvance(text))
        margins = self.contentsMargins()
        return widest + margins.left() + margins.right()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() in (
            QEvent.Type.FontChange,
            QEvent.Type.StyleChange,
            QEvent.Type.ContentsRectChange,
        ):
            self._reserve_width()

    def _reserve_width(self) -> None:
        self.setMinimumWidth(self.reserved_width())


class StatusBar(QStatusBar):
    """Galley's status bar. See the module docstring for the slot order."""

    state_clicked = Signal()
    cancel_clicked = Signal()
    convert_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # Before the stylesheet, whose change event redraws the check mark.
        # The words say it too, so the check mark is not the only cue.
        self._check = PlainLabel()
        self._check.setObjectName("statusIcon")
        self._check.setContentsMargins(8, 0, 0, 0)
        self._check.hide()
        self.setStyleSheet(status_bar_style())
        self.setSizeGripEnabled(True)
        font = ui_font()
        font.setPixelSize(STATUS_FONT_PX)
        self._spinner = _busy_bar("formatSpinner", SPINNER_WIDTH_PX)
        self._spinner.setAccessibleName(SPINNER_ACCESSIBLE_NAME)
        self._message = StatusMessage("Ready")
        self._message.setObjectName("statusMessage")
        self._message.setStyleSheet(muted_text_style())
        self._message.setFont(font)
        self._message.clicked.connect(self.state_clicked)
        self._counts = _text_slot("statusCounts", font, COUNTS_RESERVE)
        self._counts.setContentsMargins(8, 0, 8, 0)
        self._counts.hide()
        self._progress = _busy_bar("writeProgress", PROGRESS_WIDTH_PX)
        self._progress.setAccessibleName(PROGRESS_ACCESSIBLE_NAME)
        self._cancel = QPushButton("Cancel")
        self._cancel.setObjectName("cancelButton")
        self._cancel.setAccessibleName("Cancel")
        self._cancel.hide()
        self._cancel.clicked.connect(self.cancel_clicked)
        # Text beside the icon, never icon-only (Bill, #195 B9).
        self._convert = QPushButton(CONVERT_TEXT)
        self._convert.setObjectName("convertPythonButton")
        self._convert.setAccessibleName(CONVERT_TEXT)
        self._convert.setToolTip(CONVERT_TOOLTIP)
        self._convert.setIcon(toolbar_icon(CONVERT_TEXT))
        self._convert.hide()
        self._convert.clicked.connect(self.convert_clicked)
        self._direction = _text_slot("directionLabel", font, INFO_RESERVE)
        self._announcement = ""
        self.addWidget(self._spinner)
        self.addWidget(self._check)
        self.addWidget(self._message, 1)
        self.addWidget(self._counts)
        self.addWidget(self._progress)
        self.addWidget(self._cancel)
        self.addWidget(self._convert)
        self.addPermanentWidget(self._direction)
        # The footer's last control, so Tab reaches it after Cancel.
        QWidget.setTabOrder(self._cancel, self._convert)
        # Adding a widget rebuilds the layout, so set the margins last.
        layout = self.layout()
        if layout is not None:
            layout.setContentsMargins(8, 0, 8, 0)

    def set_state(self, text: str, detail: str = "") -> None:
        """Show ordinary state text that does not open the pane.

        ``detail`` goes in the tooltip and accessible description only.
        """
        self._check.hide()
        self._message.show_text(text, detail)

    def set_valid_state(self, text: str) -> None:
        """Show ``text``, such as ``Valid JSON.``, after a check mark."""
        self._message.show_text(text)
        self._draw_check()
        self._check.show()

    def check_shown(self) -> bool:
        """True while the state text has a check mark."""
        return not self._check.isHidden()

    def set_problem_count(self, count: int) -> None:
        """Show ``N problems`` in the state slot and accept a click."""
        self._check.hide()
        self._message.show_problem_count(count)

    def set_convert_offer(self, shown: bool) -> None:
        """Show or hide the Convert from Python button (#195 B9)."""
        self._convert.setVisible(shown)

    def convert_offered(self) -> bool:
        return not self._convert.isHidden()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() not in (
            QEvent.Type.PaletteChange,
            QEvent.Type.ApplicationPaletteChange,
        ):
            return
        # The icon is drawn in the palette's text color, so redraw it. The
        # stylesheet sends this event before the button is built.
        convert = getattr(self, "_convert", None)
        if convert is not None:
            convert.setIcon(toolbar_icon(CONVERT_TEXT))
        if self.check_shown():
            self._draw_check()

    def _draw_check(self) -> None:
        """Draw Validate's glyph in the state text's palette role."""
        icon = toolbar_icon("Validate")
        self._check.setPixmap(icon.pixmap(CHECK_ICON_PX, CHECK_ICON_PX))

    def announce(self, text: str) -> None:
        """Ask screen readers to read ``text`` now, from the state slot."""
        self._announcement = text
        QAccessible.updateAccessibility(
            QAccessibleAnnouncementEvent(self._message, text)
        )

    def tab_stops(self) -> list[QWidget]:
        """The footer's keyboard controls, left to right.

        The message only takes focus while it is a link, so it comes last.
        """
        return [self._cancel, self._convert, self._message]

    def last_announcement(self) -> str:
        return self._announcement

    def state_text(self) -> str:
        """The full state text, even while the slot shows it elided."""
        return self._message.full_text()

    def set_counts(self, text: str) -> None:
        """Show a tally such as ``5 differences``. Empty text hides the slot.

        The slot reserves room for ``99999 differences``. A longer tally
        widens it until the slot is cleared.
        """
        counts = self._counts
        if not text:
            counts.clear()
            counts.setAccessibleName("")
            counts.setMinimumWidth(counts.reserved_width())
            counts.hide()
            return
        counts.setText(text)
        counts.setAccessibleName(text)
        counts.setMinimumWidth(max(counts.minimumWidth(), counts.sizeHint().width()))
        counts.show()

    def counts_text(self) -> str:
        return self._counts.text()

    def set_info(self, text: str) -> None:
        """Show the right-hand info text, today the format direction.

        Screen readers hear the same text (Bill, #91).
        """
        self._direction.setText(text)
        self._direction.setAccessibleName(text)

    def info_text(self) -> str:
        return self._direction.text()

    def set_busy(
        self,
        busy: Busy,
        name: str = SPINNER_ACCESSIBLE_NAME,
        progress_name: str = PROGRESS_ACCESSIBLE_NAME,
        *,
        cancel: bool = False,
    ) -> None:
        """Show the spinner, the progress bar with Cancel, or neither.

        ``name`` is the spinner's accessible name, such as ``Opening``, and
        ``progress_name`` the progress bar's, such as ``Copying progress``.
        ``cancel`` shows Cancel beside the spinner too, as Compare does.
        """
        self._spinner.setAccessibleName(name)
        self._progress.setAccessibleName(progress_name)
        if busy is Busy.PROGRESS:
            self._progress.show()
            self._spinner.hide()
            self._cancel.show()
        elif busy is Busy.SPINNER:
            self._spinner.show()
            self._progress.hide()
            self._cancel.setVisible(cancel)
        else:
            self._progress.hide()
            self._spinner.hide()
            self._cancel.hide()

    def progress_visible(self) -> bool:
        """True while the progress bar is on screen."""
        return self._progress.isVisible()


def _busy_bar(name: str, width: int) -> QProgressBar:
    bar = QProgressBar()
    bar.setObjectName(name)
    bar.setRange(0, 0)
    bar.setTextVisible(False)
    bar.setFixedWidth(width)
    bar.setStyleSheet(progress_style())
    bar.hide()
    return bar


def _text_slot(name: str, font: QFont, reserve: tuple[str, ...]) -> ReservedLabel:
    label = ReservedLabel(reserve)
    label.setObjectName(name)
    label.setStyleSheet(muted_text_style())
    label.setFont(font)
    return label
