"""Status-bar message. A problem count can be activated to show the pane."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import (
    QAccessible,
    QAccessibleInterface,
    QFocusEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QAccessibleWidget,
    QLabel,
    QWidget,
)

from galley.app.problem_text import problem_count_text
from galley.app.theme import pane_edge_colors

_RING_PX = 2
_ACTIVATION_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)


class _MessageAccessible(QAccessibleWidget):
    """Reads as a link while the message opens the Problems pane."""

    def __init__(self, widget: "StatusMessage") -> None:
        super().__init__(widget, QAccessible.Role.StaticText)
        self._message = widget

    def role(self) -> QAccessible.Role:
        if self._message.is_link():
            return QAccessible.Role.Link
        return QAccessible.Role.StaticText

    def actionNames(self) -> list[str]:
        if self._message.is_link():
            return [QAccessible.actionText(QAccessible.pressAction())]
        return []

    def doAction(self, actionName: str) -> bool:
        if self._message.is_link() and actionName == QAccessible.actionText(
            QAccessible.pressAction()
        ):
            self._message.clicked.emit()
            return True
        return False


_factory_installed = False


def _accessible_for(class_name: str, obj: object) -> QAccessibleInterface | None:
    if class_name == "StatusMessage" and isinstance(obj, StatusMessage):
        return _MessageAccessible(obj)
    return None


def _install_accessibility() -> None:
    global _factory_installed
    if _factory_installed:
        return
    _factory_installed = True
    QAccessible.installFactory(_accessible_for)


class StatusMessage(QLabel):
    """Left-hand status text. Problem counts open the Problems pane.

    Text too long for the slot is elided on screen only. ``text()`` and
    ``full_text()`` return the full message; ``displayed_text()`` is what
    the label paints. The full text also goes in the tooltip and the
    accessible description while it is elided. A ``detail``, such as an
    opened file's full path, goes in both and never on screen.

    While it is a link it takes keyboard focus, shows the style's focus
    rect, and Return, Enter and Space do what a click does. Plain text is
    never a Tab stop.
    """

    clicked = Signal()

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._full_text = text
        self._detail = ""
        self._clickable = False
        self.setContentsMargins(8, 0, 8, 0)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        _install_accessibility()

    def is_link(self) -> bool:
        """True while the message is a link that opens the Problems pane."""
        return self._clickable

    def show_text(self, text: str, detail: str = "") -> None:
        """Show ordinary status text that does not open the pane."""
        self._detail = detail
        self._set_clickable(False)
        self._set_full_text(text)
        self.setAccessibleName(text)

    def show_problem_count(self, count: int) -> None:
        """Show ``N problems`` and accept a click."""
        label = problem_count_text(count)
        self._detail = ""
        self._set_clickable(True)
        self._set_full_text(label)
        self.setAccessibleName(f"{label}. Show problems.")

    def full_text(self) -> str:
        """The text as set, before any eliding."""
        return self._full_text

    def text(self) -> str:
        """The full message, never the elided one, so callers can compare it."""
        return self._full_text

    def setText(self, text: str) -> None:
        self._set_full_text(text)

    def detail(self) -> str:
        """Off-screen detail for the tooltip and accessible description."""
        return self._detail

    def displayed_text(self) -> str:
        """The text the label paints, elided when the slot is too narrow."""
        return QLabel.text(self)

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        margins = self.contentsMargins()
        full = self.fontMetrics().horizontalAdvance(self._full_text)
        return QSize(
            max(hint.width(), full + margins.left() + margins.right()), hint.height()
        )

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        margins = self.contentsMargins()
        ellipsis = self.fontMetrics().horizontalAdvance("…")
        return QSize(ellipsis + margins.left() + margins.right(), hint.height())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._elide()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._elide()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._clickable and event.key() in _ACTIVATION_KEYS:
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if not (self._clickable and self.hasFocus()):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        pen = QPen(pane_edge_colors(self.palette())[1])
        pen.setWidth(_RING_PX)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        inset = _RING_PX // 2
        painter.drawRect(self.rect().adjusted(inset, inset, -inset - 1, -inset - 1))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._clickable and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def _set_clickable(self, clickable: bool) -> None:
        self._clickable = clickable
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.clearFocus()
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.update()

    def _set_full_text(self, text: str) -> None:
        self._full_text = text
        self._elide()

    def _elide(self) -> None:
        width = self.contentsRect().width()
        shown = self._full_text
        if self.isVisible() and width > 0:
            shown = self.fontMetrics().elidedText(
                self._full_text, Qt.TextElideMode.ElideRight, width
            )
        elided = shown != self._full_text
        if self.displayed_text() != shown:
            QLabel.setText(self, shown)
        parts = [self._full_text] if elided else []
        if self._detail:
            parts.append(self._detail)
        self.setToolTip("\n".join(parts))
        self.setAccessibleDescription("\n".join(parts))
