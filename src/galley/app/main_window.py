"""Galley main window: menus, toolbar, panes, and status bar."""

import html
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import (
    QDateTime,
    QEvent,
    QLocale,
    QObject,
    QPoint,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QCloseEvent,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QKeyEvent,
    QKeySequence,
    QResizeEvent,
    QShowEvent,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFontDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
    QPushButton,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from galley.app.about import show_about_dialog
from galley.app.actions import (
    ShellActions,
    coming_soon_wrapper,
    is_unbuilt,
    not_available_text,
    set_busy,
    set_not_available,
)
from galley.app.appearance import (
    MODE_DARK,
    MODE_LIGHT,
    MODE_SYSTEM,
    application_appearance,
)
from galley.app.compare_mode import CompareHost, CompareMode
from galley.app.copy_as import (
    COPY_AS_BUSY_MESSAGE,
    COPY_AS_BUSY_NAME,
    COPY_AS_FAILED_MESSAGE,
    COPY_AS_PROGRESS_NAME,
    COPY_AS_TITLE,
    COPY_CANCELED_MESSAGE,
    MASK_HELP,
    copied_text,
    copy_as_inline_limit,
)
from galley.app.editor import CodeEditor, fold_status_text, raw_text
from galley.app.editor_font import (
    CHOOSE_FONT_NATIVE,
    CHOOSE_FONT_SETS_SIZE,
    CHOOSE_FONT_TITLE,
    DEFAULT_SIZE,
    MAX_SIZE,
    MIN_SIZE,
    clamp_size,
    install_editor_font,
    is_monospace_family,
)
from galley.app.escape_string import (
    StringResult,
    convert_python_too_large_message,
    escape_input,
    escape_too_large_message,
    format_too_large_message,
    unescape_input,
    unescape_too_large_message,
)
from galley.app.file_drop import dropped_files
from galley.app.find_bar import FindBar
from galley.app.fonts import ui_font
from galley.app.icons import toolbar_icon
from galley.app.indent import DEFAULT_INDENT_CHOICE, YAML_TAB_REASON, indent_unit

# The size thresholds live in limits.py so the editor can read them too.
# Tests and callers still import them from here.
from galley.app.limits import (
    _SI_KB,
    _SI_MB,
    HTML_BUSY_BYTES,
    HTML_PROGRESS_BYTES,
    HTML_WARNING_BYTES,
    JSON_BUSY_BYTES,
    JSON_PROGRESS_BYTES,
    JSON_WARNING_BYTES,
    MARKUP_FORMAT_LIMIT_BYTES,
    PYTHON_TO_JSON_BYTES,
    PYTHON_TO_YAML_BYTES,
    XML_BUSY_BYTES,
    XML_PROGRESS_BYTES,
    XML_WARNING_BYTES,
    YAML_BUSY_BYTES,
    YAML_PROGRESS_BYTES,
    YAML_TAB_BUSY_BYTES,
    YAML_TAB_PROGRESS_BYTES,
    YAML_WARNING_BYTES,
)
from galley.app.open_file import (
    OPEN_DIALOG_CAPTION,
    OPEN_FILE_FILTER,
    OPEN_WHILE_FORMATTING_TOOLTIP,
    OPENED_STATUS_MS,
    REPLACE_BUTTON,
    FileReader,
    InputDocument,
    input_needs_replace,
    load_last_open_dir,
    save_last_open_dir,
)
from galley.app.open_text import (
    DROP_WHILE_FORMATTING_TEXT,
    input_window_title,
    open_error_text,
    opened_first_text,
    opened_text,
    opening_text,
    replace_input_text,
)
from galley.app.output_options import OutputOptionsPopover
from galley.app.pane import PaneKind, PaneRole, PaneWidget
from galley.app.parse_session import ParseSession
from galley.app.problem_text import (
    DisplayProblem,
    announcement_text,
    message_for,
    problem_count_text,
    row_accessible_name,
)
from galley.app.problems_pane import SHOW_REPLACE_TABS_BUTTON, ProblemsPane
from galley.app.problems_settings import (
    MIN_WIDTH,
    STATE_CLOSED,
    STATE_MINIMIZED,
    STATE_OPEN,
    STRIP_WIDTH,
    load_indent_size,
    load_problems_preferences,
    load_sort_keys,
    load_split_sizes,
    load_stacked_panes,
    save_indent_size,
    save_problems_preferences,
    save_sort_keys,
    save_split_sizes,
    save_stacked_panes,
)
from galley.app.recent_files import RecentFilesMenu, remember_recent_file
from galley.app.regex_session import RegexSession
from galley.app.shortcuts import COLLAPSE_ALL, EXPAND_ALL, FOLD, UNFOLD
from galley.app.shortcuts import native_chord_text as chord_text
from galley.app.splitter import PaneSplitter
from galley.app.stale_cue import banner_text, stale_tooltip, stale_when

# Re-exported: tests and callers import the slot widths from here.
from galley.app.status_bar import PROGRESS_WIDTH_PX as PROGRESS_WIDTH_PX
from galley.app.status_bar import SPINNER_WIDTH_PX as SPINNER_WIDTH_PX
from galley.app.status_bar import Busy, StatusBar
from galley.app.style import (
    menu_style,
    muted_text_style,
    primary_button_style,
)
from galley.app.tab_repair import replace_leading_tabs
from galley.app.toolbar import MainToolbar
from galley.core.convert_python import NOT_PYTHON, ConvertError, convert_python
from galley.core.folds import FoldRange, unpack_ranges
from galley.core.format import _has_tab
from galley.core.formats import HTML, XML, YAML, format_named, targets_for
from galley.core.load import LoadedDocument, LoadError
from galley.core.mask import CopyAsMode, CopyAsResult
from galley.core.problems import Problem
from galley.core.worker import CopyAsEvent, CopyAsFailureEvent, CopyAsJob, run_copy_as

NOT_YET_MESSAGE = "Not yet available."
# Rows that mean Input is a Python dictionary, so the status bar offers
# Convert from Python (Bill, #195 B9).
CONVERT_OFFER_CODES = frozenset({"python_literal", "python_tuple", "single_quotes"})
# A Convert from Python error's row code. It has its own sentence.
CONVERT_PROBLEM_CODE = "python_convert"
NOTHING_TO_FOLD = "nothing to fold"
# Format and Minify both put the previous result back (Bill, D9).
CANCELLED_MESSAGE = "Canceled. Showing the previous result."
FORMATTING_MESSAGE = "Formatting…"
# Words, not only the pressed Sort keys button, say the output was sorted.
SORTED_KEYS_SUFFIX = "· keys sorted A–Z"
# Sort keys has its own reason for a format without keys (Bill, #135).
SORT_KEYS_NOT_APPLICABLE = "Sort keys doesn't apply to {label}"
FORMAT_ACCESSIBLE_NAME = "Format"
FORMAT_BUSY_DESCRIPTION = "Format is running. Press Cancel to stop."
FORMAT_BUSY_TOOLTIP = "Formatting… press Cancel to stop"
FORMAT_NOT_STARTED_MESSAGE = (
    "Formatting didn't start. The formatter is shut down or already running."
)
SIZE_WARNING_DETAIL = (
    "Large documents can take a while to format. You can cancel while it runs."
)
_NOT_YET_MS = 4000
# Minify (Bill). Each status shows for 4 s, like an opened file's.
MINIFIED_MESSAGE = "Minified JSON."
MINIFY_FAILED_MESSAGE = "Can't minify: the JSON has errors. See Problems."
MINIFY_NOT_AVAILABLE = "Minify works on JSON."
MINIFY_STATUS_MS = OPENED_STATUS_MS
# A Minify job's busy words. The busy state is on Minify, not Format.
MINIFYING_MESSAGE = "Minifying…"
MINIFY_CANCELLED_MESSAGE = CANCELLED_MESSAGE
MINIFY_BUSY_TOOLTIP = "Minifying… press Cancel to stop"
MINIFY_BUSY_DESCRIPTION = "Minify is running. Press Cancel to stop."
# Format's size question in Minify's words.
MINIFY_SIZE_QUESTION = "Minify this {size} document?"
MINIFY_ANYWAY = "Minify anyway"
MINIFY_SIZE_DETAIL = (
    "Large documents can take a while to minify. You can cancel while it runs."
)
# Validate (Chief's brief). "Valid JSON." shows with a check mark for 4 s.
VALID_MESSAGE = "Valid {label}."
VALIDATE_STATUS_MS = OPENED_STATUS_MS
VALIDATE_NOT_AVAILABLE = "Validate works on JSON, YAML and XML."
# Format's and Validate's tooltip while they are greyed out for empty Input.
INPUT_EMPTY = "Input is empty."
VALIDATE_EMPTY = INPUT_EMPTY
# A Validate job's busy words, in Minify's pattern. The busy state is on
# Validate, not Format.
VALIDATING_MESSAGE = "Validating…"
VALIDATE_CANCELLED_MESSAGE = "Validating canceled."
VALIDATE_BUSY_TOOLTIP = "Validating… press Cancel to stop"
VALIDATE_BUSY_DESCRIPTION = "Validate is running. Press Cancel to stop."
# Format's size question in Validate's words.
VALIDATE_SIZE_QUESTION = "Validate this {size} document?"
VALIDATE_ANYWAY = "Validate anyway"
VALIDATE_SIZE_DETAIL = (
    "Large documents can take a while to validate. You can cancel while it runs."
)

# Final timings. The busy indicator waits 500 ms, the progress bar and
# Cancel wait 2 s, and the status text counts up from 10 s.
SPINNER_REVEAL_MS = 500
PROGRESS_BAR_REVEAL_MS = 2000
ELAPSED_STATUS_MS = 10_000
CANCELED_STATUS_MS = 3_000
# "Opening file.json…" waits as long as the format spinner (ADR 0001).
OPEN_REVEAL_MS = SPINNER_REVEAL_MS
OPENING_ACCESSIBLE_NAME = "Opening"


class _EditorView(NamedTuple):
    position: int
    anchor: int
    vertical: int
    horizontal: int


class _FormatButton(QPushButton):
    """Format button sized for its widest label.

    The toolbar measures Format when it reflows. Sizing for both labels
    keeps the toolbar still when a resize lands mid-job.
    """

    def __init__(self) -> None:
        super().__init__()
        self._labels: tuple[str, ...] = ()

    def set_labels(self, labels: tuple[str, ...]) -> None:
        self._labels = labels
        self.updateGeometry()

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        metrics = self.fontMetrics()
        current = metrics.horizontalAdvance(self.text())
        widest = max(
            (metrics.horizontalAdvance(label) for label in self._labels),
            default=current,
        )
        if widest > current:
            hint.setWidth(hint.width() + widest - current)
        return hint


class MainWindow(QMainWindow):
    """The single Galley window in its empty, ready state.

    ``open_started``, ``open_finished(InputDocument)`` and
    ``open_failed(kind, name)`` report each Open for loading and error
    visuals. ``kind`` is a :class:`~galley.core.load.LoadErrorKind` value.
    """

    open_started = Signal()
    open_finished = Signal(object)
    open_failed = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self._initial_show_done = False
        self._split_settled = False
        self._applying_split = False
        self._following_palette = False
        self._splitter: PaneSplitter | None = None
        self._formatting = False
        self._format_started_s = 0.0
        self._size_forces_busy = False
        self._size_forces_progress = False
        self._accepted_job_id: int | None = None
        self._size_warning_accepted = False
        self._size_warning: QMessageBox | None = None
        self._replace_box: QMessageBox | None = None
        self._loading_path: Path | None = None
        self._loading_of_files = 1
        self._open_job = 0
        self._reader = FileReader(self)
        self._reader.finished.connect(self._on_file_read)
        self._open_reveal_timer = QTimer(self)
        self._open_reveal_timer.setSingleShot(True)
        self._open_reveal_timer.timeout.connect(self._show_opening)
        self._opened_status_timer = QTimer(self)
        self._opened_status_timer.setSingleShot(True)
        self._opened_status_timer.timeout.connect(self._clear_opened_status)
        self._opened_status = ""
        self._status_before_format = "Ready"
        self._reveal_timer = QTimer(self)
        self._reveal_timer.setSingleShot(True)
        self._reveal_timer.timeout.connect(self._apply_deferred_reveal)
        self._cancel_status_timer = QTimer(self)
        self._cancel_status_timer.setSingleShot(True)
        self._cancel_status_timer.timeout.connect(self._clear_canceled_status)
        self._minify_status_timer = QTimer(self)
        self._minify_status_timer.setSingleShot(True)
        self._minify_status_timer.timeout.connect(self._clear_minify_status)
        self._minify_status = ""
        self._validate_status_timer = QTimer(self)
        self._validate_status_timer.setSingleShot(True)
        self._validate_status_timer.timeout.connect(self._clear_validate_status)
        self._validate_status = ""
        self._output_before_format = ""
        # The direction of the result in Output, such as "JSON → YAML", or ""
        # while the direction label follows the pickers (#91 D4).
        self._result_direction = ""
        # What made the result in Output ("Format", "Escape as String", …),
        # or "" while Output holds none, and what it was made with (#91 D2).
        self._result_action = ""
        self._result_settings: tuple[str, str, bool, str] | None = None
        self._result_status = ""
        self._result_made = QDateTime()
        self._stale = False
        self._stale_banner = ""
        self._format_source = "JSON"
        self._format_target = "JSON"
        self._format_sorted = False
        self._format_minify = False
        # What the running job was started with, for the Stale cue (#91 D2).
        self._format_settings: tuple[str, str, bool, str] | None = None
        self._format_validate = False
        self._format_idle_text = ""
        self._format_idle_tooltip = ""
        # The Copy As job on the worker, and what the status text needs.
        self._copy_as_job: int | None = None
        self._copy_as_started_s = 0.0
        self._copy_as_reveal_timer = QTimer(self)
        self._copy_as_reveal_timer.setSingleShot(True)
        self._copy_as_reveal_timer.timeout.connect(self._show_copying)
        self._session = ParseSession(self)
        # Regex and Whole word for both find bars: one worker, started the
        # first time either toggle is turned on.
        self._regex_session = RegexSession(self)
        # A window deleted without a close still stops both workers. This
        # holds the sessions, not the window, so it makes no cycle.
        sessions = (self._session, self._regex_session)

        def _shut_down_workers(*_args: object) -> None:
            for session in sessions:
                session.shutdown()

        self.destroyed.connect(_shut_down_workers)
        self.setWindowTitle("Galley")
        self.setFont(ui_font())
        self.resize(1280, 800)
        self.setMinimumSize(900, 600)
        self.setAutoFillBackground(True)
        self.setAcceptDrops(True)
        self._actions = ShellActions(self)
        application = QApplication.instance()
        assert isinstance(application, QApplication)
        # Read before the first show, so the editors never paint the default.
        self._editor_font = install_editor_font(application)
        self._build_menus()
        self._input_pane = PaneWidget(PaneRole.INPUT)
        self._output_pane = PaneWidget(PaneRole.OUTPUT)
        # Only Output folds in v1 (#64).
        self._output_pane.editor.set_folding_enabled(True)
        self._share_find_toggles()
        self._active_editor = self._input_pane.editor
        # The JSON or YAML Output to go back to after XML Input (B1 on #63).
        self._last_value_output = self._output_pane.format_name()
        self._splitter = self._build_splitter()
        self._problems_state, self._problems_width = load_problems_preferences()
        self._applying_problems_layout = False
        self._problems_pane = ProblemsPane()
        self._problems_splitter = self._build_problems_splitter()
        self._sync_problems_action()
        self._editing = self._build_caption()
        self._format_button = self._build_format_button()
        toolbar = self._build_toolbar()
        self._toolbar = toolbar
        self._status = self._build_status_bar()
        self._output_options = self._build_output_options()
        self._assemble(toolbar)
        self._connect()
        self._set_syntax_colors(True)
        self._sync_input_state()
        self._sync_output_state()
        self._sync_direction()
        self._apply_saved_split()
        self._layout_problems()
        self._restore_stacked_panes()
        self._restore_sort_keys()
        self._restore_indent_size()
        self._follow_editor_palette()
        self._apply_editor_font()
        self._editor_font.changed.connect(self._apply_editor_font)
        self._compare = self._build_compare()
        for bar in (
            self._input_pane.find_bar,
            self._output_pane.find_bar,
            self._compare.find_bar(),
        ):
            bar.open_changed.connect(self._sync_find_action)

    def _build_compare(self) -> CompareMode:
        """Compare mode (#65 slices 3d and 3e): the one place the window wires it in.

        Everything else lives in compare_mode.py. The held commands are the
        3d brief's list, less Format, plus the ones that would change Input
        or Output or act on the hidden Output editor. While Compare is on,
        Format, File › Open… and Open Recent go to Compare instead.
        """
        actions = self._actions
        held = (
            actions.minify,
            actions.validate,
            actions.sort_keys,
            actions.indent,
            actions.outdent,
            actions.undo,
            actions.redo,
            actions.collapse_all,
            actions.expand_all,
            actions.escape_string,
            actions.unescape_string,
            actions.convert_python,
            actions.find_replace,
            actions.output_options,
            actions.fold,
            actions.unfold,
            self._copy_as_menu.menuAction(),
            *actions.copy_as_actions().values(),
        )
        picker = self._toolbar.findChild(QComboBox, "indentSize")
        widgets = [
            picker,
            self._output_pane.options_button,
            self._input_pane.footer_paste_button,
            self._input_pane.clear_button,
        ]

        def _follow_editors() -> None:
            self._apply_editor_font()
            self._set_word_wrap(actions.word_wrap.isChecked())
            self._set_show_whitespace(actions.show_whitespace.isChecked())
            self._set_syntax_colors(True)
            self._follow_editor_palette()
            self._sync_indent_units()
            self._update_caption()
            self._sync_stale_cue()

        def _resync() -> None:
            self._sync_input_state()
            self._sync_output_state()
            self._sync_undo_actions()
            self._sync_fold_actions()
            self._order_focus()
            self._update_caption()
            self._update_focus_ring()

        def _choose_path() -> Path | None:
            chosen = self._choose_open_path()
            if chosen is not None:
                save_last_open_dir(chosen.parent)
            return chosen

        def _remember(path: Path) -> None:
            remember_recent_file(path)
            self._recent_menu.rebuild()

        def _check_format_size(
            sides: list[tuple[str, str]], proceed: Callable[[], None]
        ) -> None:
            # Format's own size rules: the markup limit, then its one sheet.
            sizes = [(_utf8_size(text), text, source) for text, source in sides]
            for size, _text, source in sizes:
                limit = _format_limit_bytes(source)
                if limit is not None and size > limit:
                    self._status.set_state(
                        format_too_large_message(si_size_up(size), si_limit(limit))
                    )
                    return
            large = [item for item in sizes if item[0] >= _warning_bytes(item[2])]
            if large and not self._size_warning_accepted:
                size, text, _source = max(large, key=lambda item: item[0])
                self._open_size_warning(text, size, then=proceed)
                return
            proceed()

        mode = CompareMode(
            CompareHost(
                window=self,
                actions=actions,
                left=self._input_pane,
                right=self._output_pane,
                results=self._problems_pane,
                status=self._status,
                session=self._session,
                regex_session=self._regex_session,
                held_actions=held,
                held_widgets=tuple(widget for widget in widgets if widget is not None),
                busy=lambda: not self.can_open() or self._copy_as_job is not None,
                format_reason=self._not_available_reason,
                apply_problems=self._apply_problems,
                clear_problems=self._clear_problems,
                problems_state=lambda: self._problems_state,
                set_problems_state=self._set_problems_state,
                layout_problems=self._layout_problems,
                follow_editors=_follow_editors,
                bind_menu=self._bind_pane,
                toolbar_sync=self._toolbar.sync_not_available,
                resync=_resync,
                choose_path=_choose_path,
                open_left=lambda path, loaded, of_files: self.open_path(
                    path, of_files=of_files, loaded=loaded
                ),
                check_format_size=_check_format_size,
                remember_recent=_remember,
                size_text=si_size,
                indent_choice=self._toolbar.indent_choice,
                formatting_text=FORMATTING_MESSAGE,
                format_canceled_text=CANCELLED_MESSAGE,
            )
        )
        self.open_finished.connect(lambda _document: mode.left_opened())
        actions.format.triggered.disconnect(self._format)
        actions.format.triggered.connect(
            lambda _checked=False: mode.format() if mode.is_on() else self._format()
        )
        actions.open_file.triggered.disconnect(self._open_file)
        actions.open_file.triggered.connect(
            lambda _checked=False: (
                mode.open_file() if mode.is_on() else self._open_file()
            )
        )
        self._recent_menu.open_requested.disconnect(self.open_path)
        self._recent_menu.open_requested.connect(
            lambda path: (
                mode.open_recent(path) if mode.is_on() else self.open_path(path)
            )
        )
        return mode

    def start_parse_worker(self) -> None:
        """Start the warm formatter after runtime configuration."""
        self._session.start()

    def shutdown_parse_worker(self) -> None:
        """Reap the formatter and the find worker when the window is done."""
        self._session.shutdown()
        self._regex_session.shutdown()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.cancel_open()
        self._session.shutdown()
        self._regex_session.shutdown()
        super().closeEvent(event)

    def _share_find_toggles(self) -> None:
        """Both find bars use one find worker and the same Regex and Whole
        word state, for this session only.
        """
        bars = (self._input_pane.find_bar, self._output_pane.find_bar)
        for bar in bars:
            bar.set_regex_session(self._regex_session)
        for name in ("regex_button", "whole_word_button"):
            first, second = (getattr(bar, name) for bar in bars)
            first.toggled.connect(second.setChecked)
            second.toggled.connect(first.setChecked)
            first.toggled.connect(self._start_find_worker)

    def _start_find_worker(self, checked: bool) -> None:
        if checked:
            self._regex_session.start()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._initial_show_done:
            return
        self._initial_show_done = True
        self._focus_input()
        self._settle_split()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._settle_split()
        self._layout_problems()

    def _settle_split(self) -> None:
        splitter = self._splitter
        if splitter is None or self._split_settled or splitter.width() <= 200:
            return
        self._split_settled = True
        self._apply_saved_split()

    def _apply_saved_split(self) -> None:
        """Restore the last split ratio, or an even split (spec §8)."""
        splitter = self._splitter
        if splitter is None:
            return
        self._applying_split = True
        try:
            sizes = load_split_sizes()
            if sizes is None:
                splitter.apply_even_split()
            else:
                splitter.setSizes(sizes)
        finally:
            self._applying_split = False

    def _remember_split(self) -> None:
        """Save the split once it has settled. Restoring never saves."""
        splitter = self._splitter
        if splitter is None or self._applying_split or not self._split_settled:
            return
        sizes = splitter.sizes()
        if len(sizes) == 2 and min(sizes) > 0:
            save_split_sizes(sizes)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self._follow_editor_palette()
            self._refresh_toolbar_icons()
        if event.type() != QEvent.Type.WindowStateChange:
            return
        fullscreen = self.isFullScreen()
        action = self._actions.full_screen
        if action.isChecked() != fullscreen:
            action.setChecked(fullscreen)

    def _follow_editor_palette(self) -> None:
        """Keep each editor on the application Base after a scheme change."""
        if self._following_palette or not hasattr(self, "_output_pane"):
            return
        self._following_palette = True
        try:
            for editor in self._editors():
                editor.follow_application_palette()
        finally:
            self._following_palette = False

    def _refresh_toolbar_icons(self) -> None:
        """Redraw the toolbar glyphs, which keep the ink they were drawn with."""
        if not hasattr(self, "_format_button"):
            return
        for button in self.findChildren(QToolButton):
            action = button.defaultAction()
            if action is None or action.icon().isNull():
                continue
            icon_only = (
                button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
            )
            icon = toolbar_icon(action.text(), pad=not icon_only)
            action.setIcon(icon)
            button.setIcon(icon)
        self._format_button.setIcon(toolbar_icon("Format", pad=True))

    def _build_menus(self) -> None:
        actions = self._actions
        bar = self.menuBar()
        bar.setStyleSheet(menu_style())

        galley = _add_menu(bar, "Galley")
        galley.addAction(actions.quit)

        file_menu = _add_menu(bar, "File")
        file_menu.setToolTipsVisible(True)
        file_menu.addAction(actions.open_file)
        file_menu.addAction(actions.open_right_document)
        self._recent_menu = RecentFilesMenu(file_menu)
        file_menu.addMenu(self._recent_menu)

        edit = _add_menu(bar, "Edit")
        edit.addAction(actions.undo)
        edit.addAction(actions.redo)
        edit.addSeparator()
        edit.addAction(actions.cut)
        edit.addAction(actions.copy)
        self._copy_as_menu = edit.addMenu(COPY_AS_TITLE)
        self._copy_as_menu.setObjectName("menuCopyAs")
        self._copy_as_menu.setToolTipsVisible(True)
        for mode, item in actions.copy_as_actions().items():
            if mode != "original":
                # The macOS menu bar shows no tooltips, so the status bar
                # carries the help too.
                item.setToolTip(MASK_HELP)
                item.setStatusTip(MASK_HELP)
            self._copy_as_menu.addAction(item)
        edit.addAction(actions.paste)
        edit.addAction(actions.select_all)
        edit.addSeparator()
        edit.addAction(actions.indent)
        edit.addAction(actions.outdent)
        edit.addSeparator()
        edit.addAction(actions.find)
        edit.addAction(actions.find_next)
        edit.addAction(actions.find_previous)
        edit.addAction(actions.find_replace)
        edit.addSeparator()
        edit.addAction(actions.escape_string)
        edit.addAction(actions.unescape_string)
        edit.addSeparator()
        edit.addAction(actions.format)
        edit.addAction(actions.convert_python)

        view = _add_menu(bar, "View")
        font_menu = view.addMenu("Font")
        font_menu.setObjectName("menuFont")
        font_menu.addAction(actions.default_font)
        font_menu.addAction(actions.picked_font)
        font_menu.addAction(actions.choose_font)
        font_menu.addSeparator()
        font_menu.addAction(actions.bigger)
        font_menu.addAction(actions.smaller)
        font_menu.addAction(actions.actual_size)
        # Font keeps a section of its own (UI review: drop to join Word Wrap).
        view.addSeparator()
        view.addAction(actions.word_wrap)
        view.addAction(actions.show_whitespace)
        view.addAction(actions.show_problems)
        view.addAction(actions.next_problem)
        view.addAction(actions.previous_problem)
        view.addSeparator()
        view.addAction(actions.compare)
        view.addAction(actions.next_change)
        view.addAction(actions.previous_change)
        view.addAction(actions.link_scrolling)
        view.addSeparator()
        view.addAction(actions.expand_all)
        view.addAction(actions.collapse_all)
        view.addAction(actions.fold)
        view.addAction(actions.unfold)
        view.addSeparator()
        view.addAction(actions.stack_panes)
        view.addSeparator()
        self._build_appearance_menu(view)
        if _shows_own_full_screen_item():
            view.addSeparator()
            view.addAction(actions.full_screen)

        # Last on Help. AboutRole moves it into the application menu
        # where Qt relocates that role, and leaves it on Help otherwise.
        help_menu = _add_menu(bar, "Help")
        help_menu.addAction(actions.about)

        self._editor_menu = QMenu(self)
        self._editor_menu.setObjectName("editorMenu")
        self._editor_menu.addAction(actions.undo)
        self._editor_menu.addAction(actions.redo)
        self._editor_menu.addSeparator()
        self._editor_menu.addAction(actions.cut)
        self._editor_menu.addAction(actions.copy)
        self._editor_menu.addAction(actions.paste)
        self._editor_menu.addAction(actions.select_all)

        # Output's menu adds the fold commands; Input does not fold.
        self._output_editor_menu = QMenu(self)
        self._output_editor_menu.setObjectName("outputEditorMenu")
        self._output_editor_menu.addActions(self._editor_menu.actions())
        self._output_editor_menu.insertMenu(actions.paste, self._copy_as_menu)
        self._output_editor_menu.addSeparator()
        self._output_editor_menu.addAction(actions.fold)
        self._output_editor_menu.addAction(actions.unfold)
        self._output_editor_menu.addAction(actions.expand_all)
        self._output_editor_menu.addAction(actions.collapse_all)

    def _build_appearance_menu(self, view: QMenu) -> None:
        """View › Appearance: System, Light, Dark. Shared by every window."""
        menu = view.addMenu("Appearance")
        menu.setObjectName("menuAppearance")
        modes = {
            MODE_SYSTEM: self._actions.appearance_system,
            MODE_LIGHT: self._actions.appearance_light,
            MODE_DARK: self._actions.appearance_dark,
        }
        for mode, action in modes.items():
            menu.addAction(action)
            action.triggered.connect(
                lambda _checked=False, chosen=mode: self._set_appearance(chosen)
            )
        self._appearance_actions = modes
        appearance = application_appearance()
        if appearance is not None:
            appearance.mode_changed.connect(self._sync_appearance_actions)
            self._sync_appearance_actions(appearance.mode())

    def _set_appearance(self, mode: str) -> None:
        appearance = application_appearance()
        if appearance is not None:
            appearance.set_mode(mode)

    def _sync_appearance_actions(self, mode: str) -> None:
        action = self._appearance_actions.get(mode)
        if action is not None and not action.isChecked():
            action.setChecked(True)

    def _build_splitter(self) -> PaneSplitter:
        splitter = PaneSplitter()
        splitter.addWidget(self._input_pane)
        splitter.addWidget(self._output_pane)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.split_changed.connect(self._remember_split)
        return splitter

    def _build_problems_splitter(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setObjectName("problemsSplitter")
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._problems_pane)
        splitter.addWidget(self._splitter)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.splitterMoved.connect(self._on_problems_splitter_moved)
        self._problems_pane.width_changed.connect(self._remember_problems_width)
        # A tab or a count changes how wide the header must be.
        self._problems_pane.tabs_changed.connect(self._layout_problems)
        return splitter

    def _build_caption(self) -> QLabel:
        caption = QLabel(_editing_text(self._input_pane.title))
        caption.setObjectName("editingCaption")
        caption.setTextFormat(Qt.TextFormat.RichText)
        caption.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        caption.setStyleSheet(muted_text_style())
        font = ui_font()
        font.setPixelSize(11)
        caption.setFont(font)
        width = max(
            caption.fontMetrics().horizontalAdvance(f"Editing {pane.title}")
            for pane in (self._input_pane, self._output_pane)
        )
        caption.setMinimumWidth(width + 8)
        caption.setMinimumHeight(caption.fontMetrics().height() + 2)
        return caption

    def _build_format_button(self) -> QPushButton:
        button = _FormatButton()
        button.setObjectName("formatButton")
        button.setAccessibleName(FORMAT_ACCESSIBLE_NAME)
        button.setIcon(toolbar_icon("Format", pad=True))
        button.setStyleSheet(primary_button_style())
        button.setMinimumHeight(28)
        hint = self._actions.format.shortcut().toString(
            QKeySequence.SequenceFormat.NativeText
        )
        self._format_idle_text = f"{{·}} Format {hint}".rstrip()
        self._format_idle_tooltip = f"Format ({hint})" if hint else "Format"
        button.setText(self._format_idle_text)
        button.setToolTip(self._format_idle_tooltip)
        button.set_labels((self._format_idle_text, FORMATTING_MESSAGE))
        self._format_button = button
        self._actions.format.enabledChanged.connect(self._on_format_action_enabled)
        button.setEnabled(self._actions.format.isEnabled())
        button.clicked.connect(self._actions.format.trigger)
        return button

    def _build_toolbar(self) -> MainToolbar:
        return MainToolbar(self._actions, self._format_button, self._editing)

    def _build_output_options(self) -> OutputOptionsPopover:
        popover = OutputOptionsPopover(self._actions.sort_keys, self)
        popover.set_output_format(self._output_pane.format_combo.currentText())
        return popover

    def _build_status_bar(self) -> StatusBar:
        status = StatusBar()
        self.setStatusBar(status)
        status.state_clicked.connect(self._on_status_clicked)
        return status

    def _assemble(self, toolbar: QWidget) -> None:
        central = QWidget()
        central.setObjectName("central")
        central.setAutoFillBackground(True)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(toolbar)
        host = QWidget()
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(16, 8, 16, 8)
        host_layout.addWidget(self._problems_splitter)
        layout.addWidget(host, 1)
        self.setCentralWidget(central)

    def _connect(self) -> None:
        actions = self._actions
        actions.about.triggered.connect(self._show_about)
        actions.open_file.triggered.connect(self._open_file)
        self._recent_menu.open_requested.connect(self.open_path)
        self.open_finished.connect(self._remember_recent)
        for stub in actions.stubs():
            stub.triggered.connect(self._not_yet)
        actions.quit.triggered.connect(QApplication.quit)
        # The same close as the title bar button, so closeEvent still runs.
        self.addAction(actions.close_window)
        actions.close_window.triggered.connect(self.close)
        actions.undo.triggered.connect(self._undo)
        actions.redo.triggered.connect(self._redo)
        actions.cut.triggered.connect(self._cut)
        actions.copy.triggered.connect(self._copy)
        for mode, item in actions.copy_as_actions().items():
            item.triggered.connect(lambda _checked=False, m=mode: self._copy_as(m))
        actions.paste.triggered.connect(self._paste)
        actions.select_all.triggered.connect(self._select_all)
        actions.indent.triggered.connect(self._indent_lines)
        actions.outdent.triggered.connect(self._outdent_lines)
        actions.find.triggered.connect(self._open_find)
        actions.find_next.triggered.connect(self._find_next)
        actions.find_previous.triggered.connect(self._find_previous)
        actions.find_replace.triggered.connect(self._open_find_replace)
        actions.word_wrap.toggled.connect(self._set_word_wrap)
        actions.show_whitespace.toggled.connect(self._set_show_whitespace)
        actions.default_font.triggered.connect(
            lambda _checked=False: self._editor_font.set_family("")
        )
        actions.picked_font.triggered.connect(
            lambda _checked=False: self._editor_font.set_family(
                self._editor_font.picked_family()
            )
        )
        actions.choose_font.triggered.connect(self._choose_font)
        actions.bigger.triggered.connect(lambda: self._editor_font.step(1))
        actions.smaller.triggered.connect(lambda: self._editor_font.step(-1))
        actions.actual_size.triggered.connect(self._editor_font.reset_size)
        actions.full_screen.toggled.connect(self._set_full_screen)
        actions.format.triggered.connect(self._format)
        actions.minify.triggered.connect(self._minify)
        actions.validate.triggered.connect(self._validate)
        actions.convert_python.triggered.connect(self._convert_python)
        actions.escape_string.triggered.connect(self._escape_string)
        actions.unescape_string.triggered.connect(self._unescape_string)
        actions.show_problems.toggled.connect(self._on_show_problems_toggled)
        actions.stack_panes.toggled.connect(self._on_stack_panes_toggled)
        actions.sort_keys.toggled.connect(save_sort_keys)
        actions.next_problem.triggered.connect(self._next_problem)
        actions.previous_problem.triggered.connect(self._previous_problem)
        actions.expand_all.triggered.connect(self._expand_all)
        actions.collapse_all.triggered.connect(self._collapse_all)
        actions.fold.triggered.connect(self._output_pane.editor.fold_at_cursor)
        actions.unfold.triggered.connect(self._output_pane.editor.unfold_at_cursor)
        self._output_pane.editor.folds_changed.connect(self._sync_fold_actions)
        self._output_pane.editor.fold_toggled.connect(self._announce_fold)
        self._status.cancel_clicked.connect(self._cancel_format)
        self._status.convert_clicked.connect(self._actions.convert_python.trigger)
        self._session.write_progress.connect(self._on_write_progress)
        self._session.succeeded.connect(self._on_format_succeeded)
        self._session.failed.connect(self._on_format_failed)
        self._session.problems_found.connect(self._on_problems)
        self._session.copy_as_finished.connect(self._on_copy_as_finished)
        self._session.copy_as_failed.connect(self._on_copy_as_failed)
        self._problems_pane.jump_requested.connect(self._jump_to_problem)
        self._problems_pane.close_requested.connect(self._close_problems)
        self._problems_pane.minimize_requested.connect(self._minimize_problems)
        self._problems_pane.expand_requested.connect(self._expand_problems)
        self._problems_pane.replace_tabs_requested.connect(self._replace_tabs)
        self._problems_pane.focus_editor_requested.connect(self._focus_input)
        self._input_pane.editor.problem_marker_clicked.connect(
            self._problems_pane.select_line
        )
        self._order_focus()

        self._input_pane.editor.textChanged.connect(self._sync_input_state)
        self._output_pane.editor.textChanged.connect(self._sync_output_state)
        # Output follows Input before the direction is shown.
        self._input_pane.format_changed.connect(self._follow_input_format)
        self._input_pane.format_changed.connect(self._sync_direction)
        self._output_pane.format_changed.connect(self._remember_output_format)
        self._output_pane.format_changed.connect(self._sync_direction)
        # Any change to what Format would read makes a result stale (#91 D2).
        self._input_pane.editor.textChanged.connect(self._on_input_edited)
        self._input_pane.format_changed.connect(self._on_result_setting_changed)
        self._output_pane.format_changed.connect(self._on_result_setting_changed)
        self._actions.sort_keys.toggled.connect(self._on_result_setting_changed)
        self._toolbar.indent_choice_changed.connect(self._on_result_setting_changed)
        self._input_pane.format_changed.connect(self._sync_indent_units)
        self._output_pane.format_changed.connect(self._sync_indent_units)
        self._toolbar.indent_choice_changed.connect(self._on_indent_choice)
        self._output_pane.format_changed.connect(self._output_options.set_output_format)
        self._output_options.indent_chosen.connect(self._toolbar.set_indent_choice)
        self._output_options.reset_requested.connect(self._reset_output_options)
        self._bind_pane(self._input_pane)
        self._bind_pane(self._output_pane)
        for editor in self._editors():
            editor.undoAvailable.connect(self._sync_undo_actions)
            editor.redoAvailable.connect(self._sync_undo_actions)
        self._sync_undo_actions()

        input_paste = self._input_pane.paste_button
        footer_paste = self._input_pane.footer_paste_button
        open_button = self._input_pane.open_button
        clear_button = self._input_pane.clear_button
        if input_paste is not None:
            input_paste.clicked.connect(self._paste_input)
        if footer_paste is not None:
            footer_paste.clicked.connect(self._paste_input)
        if open_button is not None:
            open_button.clicked.connect(actions.open_file.trigger)
        if clear_button is not None:
            clear_button.clicked.connect(self._clear_input)

        options = self._output_pane.options_button
        copy_output = self._output_pane.copy_button
        if options is not None:
            options.clicked.connect(actions.output_options.trigger)
        actions.output_options.triggered.connect(self._toggle_output_options)
        if copy_output is not None:
            copy_output.clicked.connect(self._copy_output)

        self._shield_unbuilt_controls()
        application = QApplication.instance()
        if isinstance(application, QApplication):
            application.focusChanged.connect(self._on_focus_changed)
            application.installEventFilter(self)

    def _shield_unbuilt_controls(self) -> None:
        """Keep Coming soon on disabled buttons that are not toolbar actions."""
        actions = self._actions
        open_button = self._input_pane.open_button
        if open_button is not None:
            coming_soon_wrapper(open_button, actions.open_file)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Esc cancels the running format or large Copy As from any editor."""
        if not isinstance(watched, QObject):
            return False
        if (
            (self._formatting or self._copy_as_job is not None)
            and event.type() == QEvent.Type.KeyPress
            and isinstance(event, QKeyEvent)
            and event.key() == Qt.Key.Key_Escape
            and _is_inside(watched if isinstance(watched, QWidget) else None, self)
            # Esc in the Output Options popover closes the popover.
            and not _is_inside(
                watched if isinstance(watched, QWidget) else None,
                self._output_options,
            )
        ):
            self._cancel_format()
            return True
        return super().eventFilter(watched, event)

    def _bind_pane(self, pane: PaneWidget) -> None:
        viewport = pane.editor.viewport()
        viewport.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        viewport.customContextMenuRequested.connect(self._show_editor_menu)

    def _show_editor_menu(self, pos: QPoint) -> None:
        source = self.sender()
        if not isinstance(source, QWidget):
            return
        menu = self._editor_menu
        if source is self._output_pane.editor.viewport():
            menu = self._output_editor_menu
        menu.popup(source.mapToGlobal(pos))

    def _show_about(self) -> None:
        show_about_dialog(self)

    def _toggle_output_options(self) -> None:
        """Open the Output Options popover from the Options link, or close it."""
        popover = self._output_options
        options = self._output_pane.options_button
        if popover.isVisible():
            popover.close()
        elif options is not None:
            popover.open_from(options)

    def _reset_output_options(self) -> None:
        """2 spaces and Sort keys off, through the toolbar's own controls."""
        self._toolbar.set_indent_choice(DEFAULT_INDENT_CHOICE)
        self._actions.sort_keys.setChecked(False)

    def _not_yet(self) -> None:
        self.statusBar().showMessage(NOT_YET_MESSAGE, _NOT_YET_MS)

    def _format(self) -> None:
        self._format_input()

    def _minify(self) -> None:
        """Write Input's JSON to Output as compact JSON. Input is unchanged.

        It is a Format job with Format's checks, limits and worker.
        """
        if self._minify_reason():
            return
        self._format_input(minify=True)

    def _validate(self) -> None:
        """Check Input with Format's checks. Output is never changed.

        It is a Format job with Format's checks, limits and worker, and it
        always reads Input, whichever pane has focus.
        """
        if self._validate_reason():
            return
        self._format_input(validate=True)

    def _format_input(self, *, minify: bool = False, validate: bool = False) -> None:
        if self._formatting or self._size_warning is not None:
            return
        if self._copy_as_job is not None:
            return
        if self._loading_path is not None:
            return
        text = self._input_pane.editor.raw_text()
        if _is_blank(text):
            return
        source = self._input_pane.format_name()
        size = _utf8_size(text)
        limit = _format_limit_bytes(source)
        if limit is not None and size > limit:
            # Like #104's guard: nothing is parsed, and both panes stay.
            self._status.set_state(
                format_too_large_message(si_size_up(size), si_limit(limit))
            )
            return
        if size >= _warning_bytes(source) and not self._size_warning_accepted:
            self._open_size_warning(text, size, minify=minify, validate=validate)
            return
        self._start_format(text, minify=minify, validate=validate)

    def _open_size_warning(
        self,
        text: str,
        size: int,
        *,
        minify: bool = False,
        validate: bool = False,
        then: Callable[[], None] | None = None,
    ) -> None:
        """Ask once, with a window-modal sheet, before a large format.

        Minify and Validate ask the same question in their own words. One
        answer covers all three. ``then`` runs on Format anyway instead of
        a Format of Input, as Format in Compare asks.
        """
        box = QMessageBox(self)
        box.setObjectName("sizeWarning")
        box.setWindowTitle("Galley")
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        if minify:
            box.setText(MINIFY_SIZE_QUESTION.format(size=si_size(size)))
            box.setInformativeText(MINIFY_SIZE_DETAIL)
            anyway_text = MINIFY_ANYWAY
        elif validate:
            box.setText(VALIDATE_SIZE_QUESTION.format(size=si_size(size)))
            box.setInformativeText(VALIDATE_SIZE_DETAIL)
            anyway_text = VALIDATE_ANYWAY
        else:
            box.setText(f"Format this {si_size(size)} document?")
            box.setInformativeText(SIZE_WARNING_DETAIL)
            anyway_text = "Format anyway"
        anyway = box.addButton(anyway_text, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        # One default for every sheet, so Minify's and Validate's can't drift
        # from Format's.
        box.setDefaultButton(anyway)
        box.setEscapeButton(cancel)
        self._size_warning = box

        def _choose() -> None:
            accepted = box.clickedButton() is anyway
            self._size_warning = None
            box.deleteLater()
            if not accepted:
                return
            self._size_warning_accepted = True
            if then is not None:
                then()
                return
            if _is_blank(self._input_pane.editor.toPlainText()):
                return
            if minify and self._minify_reason():
                return
            if validate and self._validate_reason():
                return
            self._start_format(text, minify=minify, validate=validate)

        box.finished.connect(_choose)
        box.open()

    def _start_format(
        self, text: str, *, minify: bool = False, validate: bool = False
    ) -> None:
        self._cancel_status_timer.stop()
        self._minify_status_timer.stop()
        self._validate_status_timer.stop()
        self._format_minify = minify
        self._format_validate = validate
        self._formatting = True
        self._format_started_s = _monotonic()
        self._reveal_timer.stop()
        self._status_before_format = self._status.state_text()
        self._output_before_format = self._output_pane.editor.raw_text()
        self._format_source = self._input_pane.format_name()
        # Minify writes JSON whatever Output shows; success switches it.
        # Validate reads Input in its own format and ignores Output's picker.
        if minify:
            self._format_target = "JSON"
        elif validate:
            self._format_target = self._format_source
        else:
            self._format_target = self._output_pane.format_name()
        busy, progress = _busy_progress_bytes(self._format_source, text)
        size = _utf8_size(text)
        self._size_forces_busy = size >= busy
        self._size_forces_progress = size >= progress
        self._set_editors_locked(True)
        self._status.set_busy(Busy.IDLE)
        self._sync_format_button()
        self._apply_deferred_reveal()
        self._accepted_job_id = None
        self._status.set_convert_offer(False)
        # The controls stay live while the job runs, so the result is
        # recorded with what the job read, not what they show when it lands.
        self._format_settings = (
            self._format_source,
            self._format_target,
            self._actions.sort_keys.isChecked(),
            self._toolbar.indent_choice(),
        )
        self._session.start()
        # Sort keys is greyed out for XML but keeps its check for JSON and YAML.
        # Minify keeps Input's key order: Sort keys is for Format (Bill).
        # Validate writes nothing to sort.
        self._format_sorted = (
            not minify
            and not validate
            and self._actions.sort_keys.isChecked()
            and format_named(self._format_source).loads_to_value
        )
        self._session.submit(
            text,
            self._format_source,
            self._format_target,
            sort_keys=self._format_sorted,
            minify=minify,
            validate=validate,
            indent=self._format_indent(),
        )
        self._accepted_job_id = self._session.active_job_id
        if self._accepted_job_id is None:
            self._finish_format(FORMAT_NOT_STARTED_MESSAGE)

    def _convert_python(self) -> None:
        """Convert the input literal into the output editor and show notices.

        This runs on the UI thread, so Input must be no larger than the limit
        for the Output format. Above it, Output is left unchanged.
        """
        if self._formatting:
            return
        text = self._input_pane.editor.raw_text()
        if _is_blank(text):
            return
        # The offer is spent once Convert runs, whatever the result (Bill).
        self._status.set_convert_offer(False)
        target = self._output_pane.format_name()
        settings = self._result_inputs()
        size = _utf8_size(text)
        yaml_target = target.casefold() == "yaml"
        limit = PYTHON_TO_YAML_BYTES if yaml_target else PYTHON_TO_JSON_BYTES
        if size > limit:
            self._status.set_state(convert_python_too_large_message(si_size_up(size)))
            return
        result = convert_python(text, target)
        if isinstance(result, ConvertError):
            self._show_convert_error(result)
            return
        _replace_as_one_undo(self._output_pane.editor, result.text)
        self._show_result_direction(f"Python → {target}")
        self._clear_problems()
        # "Converted to YAML." then the notes (Bill, D9).
        status = " ".join(
            (f"Converted to {target}.", *(notice.message for notice in result.notices))
        )
        self._status.set_state(status)
        self._record_result("Convert from Python", settings)

    def _show_convert_error(self, error: ConvertError) -> None:
        """A Problems row and a gutter marker, as Format's errors get (D5).

        The row is one sentence with no column; its place label shows it.
        Text that isn't Python at all also gets 6l's status sentence.
        """
        message = error.message
        if error.opener:
            # The same sentence as JSON's (Bill, #195 E7).
            message = message_for(Problem("missing_close", error.lineno, error.opener))
        row = DisplayProblem(
            error.lineno,
            message,
            row_accessible_name(message, error.lineno),
            CONVERT_PROBLEM_CODE,
            error.colno,
        )
        self._apply_problems((row,))
        if error.syntax:
            self._status.set_state(NOT_PYTHON)

    def _escape_string(self) -> None:
        """Write Input as one escaped JSON string to Output. Input is unchanged.

        This runs on the UI thread, so Input may be at most the busy size for
        the Input format, the size from which Format shows its busy
        indicator. The limit itself runs, as with Format's markup guard (#201).
        """
        if self._formatting:
            return
        text = self._input_pane.editor.raw_text()
        if text == "":
            return
        source = self._input_pane.format_name()
        settings = self._result_inputs()
        size = _utf8_size(text)
        limit = _busy_progress_bytes(source, text)[0]
        if size > limit:
            self._status.set_state(
                escape_too_large_message(si_size_up(size), si_limit(limit))
            )
            return
        # Escape parses Input as ``source`` and writes one JSON string (Bill, #207).
        self._show_string_result(
            escape_input(text, source),
            f"{source} → JSON",
            "Escape as String",
            settings,
        )

    def _unescape_string(self) -> None:
        """Format the JSON inside an escaped Input string into Output.

        This runs on the UI thread, so Input may be at most the busy size for
        the Output format, the size from which Format shows its busy
        indicator. The limit itself runs, as with Format's markup guard (#201).
        """
        if self._formatting:
            return
        text = self._input_pane.editor.raw_text()
        if text == "":
            return
        target = self._output_pane.format_name()
        settings = self._result_inputs()
        size = _utf8_size(text)
        limit = _busy_progress_bytes(target, text)[0]
        if size > limit:
            self._status.set_state(
                unescape_too_large_message(si_size_up(size), si_limit(limit))
            )
            return
        self._show_string_result(
            unescape_input(text, target),
            f"JSON → {target}",
            "Unescape String",
            settings,
        )

    def _show_string_result(
        self,
        result: StringResult,
        direction: str,
        action: str,
        settings: tuple[str, str, bool, str],
    ) -> None:
        if result.problems:
            self._apply_problems(result.problems)
            return
        if result.output is None:
            self._status.set_state(result.status)
            return
        _replace_as_one_undo(self._output_pane.editor, result.output)
        self._show_result_direction(direction)
        self._clear_problems()
        self._status.set_state(result.status)
        self._record_result(action, settings)

    def _cancel_format(self) -> None:
        """Drop the result, restore the previous output, then kill the worker.

        Cancel and Esc also stop a Copy As that runs on the worker.
        """
        if self._copy_as_job is not None:
            self._cancel_copy_as()
            return
        if not self._formatting:
            return
        self._restore_output()
        self._status.set_state(self._cancelled_message())
        self._status.announce(self._cancelled_message())
        self._cancel_status_timer.start(CANCELED_STATUS_MS)
        self._status.set_busy(Busy.IDLE)
        self._formatting = False
        self._size_forces_busy = False
        self._size_forces_progress = False
        self._reveal_timer.stop()
        self._set_editors_locked(False)
        self._sync_format_button()
        self._session.cancel()

    def _clear_canceled_status(self) -> None:
        if self._formatting or self._status.state_text() != self._cancelled_message():
            return
        restored = self._status_before_format
        count = self._problems_pane.count()
        if count and restored == problem_count_text(count):
            self._status.set_problem_count(count)
            return
        self._status.set_state(restored)

    def _on_write_progress(self, _written: int, _total: int) -> None:
        if not self._formatting:
            return
        self._apply_deferred_reveal()

    def _apply_deferred_reveal(self) -> None:
        """Show the busy indicator, then the progress bar, on time or size."""
        if not self._formatting:
            return
        elapsed = _elapsed_ms(self._format_started_s)
        progress_due = self._size_forces_progress or _reveal_due(
            PROGRESS_BAR_REVEAL_MS, self._format_started_s
        )
        busy_due = self._size_forces_busy or _reveal_due(
            SPINNER_REVEAL_MS, self._format_started_s
        )
        if progress_due:
            self._status.set_busy(Busy.PROGRESS)
            self._status.set_state(_formatting_status(elapsed, self._busy_message()))
        elif busy_due:
            self._status.set_busy(Busy.SPINNER)
            self._status.set_state(self._busy_message())
        self._arm_reveal_timer()

    def _busy_message(self) -> str:
        if self._format_validate:
            return VALIDATING_MESSAGE
        return MINIFYING_MESSAGE if self._format_minify else FORMATTING_MESSAGE

    def _cancelled_message(self) -> str:
        if self._format_validate:
            return VALIDATE_CANCELLED_MESSAGE
        return MINIFY_CANCELLED_MESSAGE if self._format_minify else CANCELLED_MESSAGE

    def _arm_reveal_timer(self) -> None:
        if not self._formatting or self._reveal_timer.isActive():
            return
        elapsed = _elapsed_ms(self._format_started_s)
        remaining: list[float] = []
        if not (
            self._size_forces_busy
            or _reveal_due(SPINNER_REVEAL_MS, self._format_started_s)
        ):
            remaining.append(SPINNER_REVEAL_MS - elapsed)
        if not (
            self._size_forces_progress
            or _reveal_due(PROGRESS_BAR_REVEAL_MS, self._format_started_s)
        ):
            remaining.append(PROGRESS_BAR_REVEAL_MS - elapsed)
        if elapsed < ELAPSED_STATUS_MS:
            remaining.append(ELAPSED_STATUS_MS - elapsed)
        elif self._status.progress_visible():
            next_second = (int(elapsed // 1000) + 1) * 1000
            remaining.append(next_second - elapsed)
        if not remaining:
            return
        self._reveal_timer.start(max(0, int(min(remaining))))

    def _on_format_succeeded(self, text: str) -> None:
        if not self._formatting:
            return
        if self._session.finished_job_id != self._accepted_job_id:
            return
        self._set_editors_locked(False)
        if self._format_validate:
            self._show_valid()
            return
        if self._format_minify:
            self._show_minified_as_json()
        output = self._output_pane.editor
        _replace_as_one_undo(output, text)
        self._show_result_direction(f"{self._format_source} → {self._format_target}")
        # The worker found the fold ranges with the text (Erik's #64 plan).
        output.set_fold_ranges(*unpack_ranges(self._session.finished_folds))
        self._clear_problems()
        self._finish_format(self._success_status())
        if self._format_minify:
            self._show_minify_status(MINIFIED_MESSAGE)
            self._status.announce(MINIFIED_MESSAGE)
        else:
            self._status.announce(self._success_status())
        self._record_result(
            "Minify" if self._format_minify else "Format", self._format_settings
        )

    def _show_valid(self) -> None:
        """Input passed Format's checks. Output is not touched (Chief's brief).

        Problems rows and gutter markers clear, and the pane keeps its
        open, minimized or closed setting, as after a Format.
        """
        label = format_named(self._format_source).label
        text = VALID_MESSAGE.format(label=label)
        self._clear_problems()
        self._finish_format(text)
        self._validate_status = text
        self._status.set_valid_state(text)
        self._status.announce(text)
        self._validate_status_timer.start(VALIDATE_STATUS_MS)

    def _clear_validate_status(self) -> None:
        if self._formatting or self._status.state_text() != self._validate_status:
            return
        self._status.set_state("Ready")

    def _show_minified_as_json(self) -> None:
        """Output shows JSON for minified text (Bill)."""
        _set_format(self._output_pane, "JSON")

    def _show_minify_status(self, text: str) -> None:
        """Show a Minify status for 4 s, then what the window shows without it."""
        self._minify_status = text
        self._status.set_state(text)
        self._minify_status_timer.start(MINIFY_STATUS_MS)

    def _clear_minify_status(self) -> None:
        if self._formatting or self._status.state_text() != self._minify_status:
            return
        count = self._problems_pane.count()
        if count:
            self._status.set_problem_count(count)
            return
        self._status.set_state("Ready")

    def _on_format_failed(self, message: str) -> None:
        if not self._formatting:
            return
        # Format was pressed while a cancelled worker was still being reaped.
        # The banner answers that press. The job is sent to the replacement
        # and still owns this format, so a later success can replace the banner.
        if self._session.has_pending_job:
            self._reveal_timer.stop()
            self._status.set_state(message)
            return
        self._finish_format(message)
        self._show_stale_banner()

    def _on_problems(self, problems: object) -> None:
        if not self._formatting or not isinstance(problems, tuple):
            return
        rows = tuple(item for item in problems if isinstance(item, DisplayProblem))
        if not rows:
            return
        if self._session.has_pending_job:
            self._reveal_timer.stop()
            self._apply_problems(rows)
            return
        count = sum(1 for row in rows if not row.is_note())
        self._finish_format(problem_count_text(count))
        self._apply_problems(rows)
        self._show_stale_banner()
        if not self._format_minify and not self._format_validate:
            self._status.set_convert_offer(
                any(row.code in CONVERT_OFFER_CODES for row in rows)
            )
        if self._format_minify:
            # Bill's error points at Problems, so it opens even when closed.
            self._set_problems_state(STATE_OPEN)
            self._show_minify_status(MINIFY_FAILED_MESSAGE)

    def _finish_format(self, status: str) -> None:
        self._cancel_status_timer.stop()
        self._formatting = False
        self._size_forces_busy = False
        self._size_forces_progress = False
        self._reveal_timer.stop()
        self._status.set_state(status)
        self._status.set_busy(Busy.IDLE)
        self._set_editors_locked(False)
        self._sync_format_button()

    def _restore_output(self) -> None:
        editor = self._output_pane.editor
        if editor.raw_text() == self._output_before_format:
            return
        editor.setPlainText(self._output_before_format)

    def _set_editors_locked(self, locked: bool) -> None:
        self._input_pane.editor.setReadOnly(locked)
        self._output_pane.editor.setReadOnly(locked)
        # Undo, Redo and Clear follow _formatting (#222).
        self._sync_undo_actions()
        self._sync_clear_button()

    def _apply_problems(self, rows: tuple[DisplayProblem, ...]) -> None:
        """Fill the pane, mark the gutter, count, and tell screen readers.

        Only listed rows get a gutter marker, so every marker has a row to
        select. The count is every problem.
        """
        pane = self._problems_pane
        pane.set_problems(rows)
        shown = pane.shown()
        messages: dict[int, list[str]] = {}
        for row in shown:
            messages.setdefault(row.lineno, []).append(row.full_message())
        self._input_pane.editor.set_problem_messages(
            {lineno: "\n".join(texts) for lineno, texts in messages.items()}
        )
        self._layout_problems()
        self._status.set_problem_count(pane.count())
        if shown:
            self._status.announce(announcement_text(pane.count(), shown[0]))

    def _clear_problems(self) -> None:
        self._problems_pane.set_problems(())
        self._input_pane.editor.set_problem_lines(set())
        self._layout_problems()

    def _next_problem(self) -> None:
        self._step_problem(forward=True)

    def _previous_problem(self) -> None:
        self._step_problem(forward=False)

    def _step_problem(self, *, forward: bool) -> None:
        """Go to the listed problem after or before the Input cursor, wrapping."""
        shown = self._problems_pane.shown()
        if not shown:
            return
        here = self._input_pane.editor.cursor_place()
        places = [(row.lineno, max(row.colno, 1)) for row in shown]
        if forward:
            later = [index for index, place in enumerate(places) if place > here]
            index = later[0] if later else 0
        else:
            earlier = [index for index, place in enumerate(places) if place < here]
            index = earlier[-1] if earlier else len(places) - 1
        self._problems_pane.select_row(index)
        self._jump_to_problem(shown[index].lineno, shown[index].colno)

    def _jump_to_problem(self, lineno: int, colno: int = 0) -> None:
        editor = self._input_pane.editor
        editor.reveal_line(lineno, colno)
        self._active_editor = editor
        self._update_caption()
        self._update_focus_ring()

    def _close_problems(self) -> None:
        self._set_problems_state(STATE_CLOSED)

    def _minimize_problems(self) -> None:
        self._set_problems_state(STATE_MINIMIZED)

    def _expand_problems(self) -> None:
        self._set_problems_state(STATE_OPEN)

    def _on_show_problems_toggled(self, checked: bool) -> None:
        self._set_problems_state(STATE_OPEN if checked else STATE_CLOSED)

    def _restore_stacked_panes(self) -> None:
        stacked = load_stacked_panes()
        action = self._actions.stack_panes
        action.blockSignals(True)
        action.setChecked(stacked)
        action.blockSignals(False)
        self._apply_stacked_layout(stacked)

    def _restore_sort_keys(self) -> None:
        action = self._actions.sort_keys
        action.blockSignals(True)
        action.setChecked(load_sort_keys())
        action.blockSignals(False)

    def _restore_indent_size(self) -> None:
        toolbar = self._toolbar
        toolbar.blockSignals(True)
        toolbar.set_indent_choice(load_indent_size())
        toolbar.blockSignals(False)
        self._sync_indent_units()

    def _on_indent_choice(self, choice: str) -> None:
        """Remember the choice. Output keeps its text until the next Format."""
        save_indent_size(choice)
        self._sync_indent_units()

    def _sync_indent_units(self) -> None:
        """Give each editor its pane's unit, and grey out Tab for YAML Output.

        A pane in YAML indents with two spaces when Tab is chosen. The
        Output Options popover shows the same choice and greys out the same
        Tab.
        """
        choice = self._toolbar.indent_choice()
        for pane in (self._input_pane, self._output_pane):
            pane.editor.set_indent_unit(indent_unit(choice, pane.format_name()))
        output = format_named(self._output_pane.format_name())
        reason = YAML_TAB_REASON if output is YAML else ""
        self._toolbar.set_tab_unavailable(reason)
        self._output_options.set_indent_choice(choice)
        self._output_options.set_tab_unavailable(reason)

    def _format_indent(self) -> str:
        """What the Format job adds per level. Minify and Validate ignore it."""
        return indent_unit(self._toolbar.indent_choice(), self._format_target)

    def _on_stack_panes_toggled(self, stacked: bool) -> None:
        self._apply_stacked_layout(stacked)
        save_stacked_panes(stacked)
        self._layout_problems()

    def _apply_stacked_layout(self, stacked: bool) -> None:
        splitter = self._splitter
        if splitter is None:
            return
        target = Qt.Orientation.Vertical if stacked else Qt.Orientation.Horizontal
        if splitter.orientation() == target:
            return
        views = tuple(_capture_editor(editor) for editor in self._editors())
        splitter.apply_stacked(stacked)
        self._restore_editor_views(views)
        # A later resize scrolls the cursor into view. Put the scroll back
        # once that layout pass has finished.
        QTimer.singleShot(0, self, lambda: self._restore_editor_views(views))

    def _restore_editor_views(self, views: tuple[_EditorView, ...]) -> None:
        for editor, view in zip(self._editors(), views, strict=True):
            _restore_editor(editor, view)

    def _on_status_clicked(self) -> None:
        if self._problems_pane.count() == 0:
            return
        self._set_problems_state(STATE_OPEN)

    def _replace_tabs(self) -> None:
        if not SHOW_REPLACE_TABS_BUTTON:
            return
        replace_leading_tabs(self._input_pane.editor)

    def _set_problems_state(self, state: str) -> None:
        self._problems_state = state
        save_problems_preferences(state, self._problems_width)
        self._sync_problems_action()
        self._layout_problems()

    def _sync_problems_action(self) -> None:
        action = self._actions.show_problems
        checked = self._problems_state != STATE_CLOSED
        if action.isChecked() == checked:
            return
        action.blockSignals(True)
        action.setChecked(checked)
        action.blockSignals(False)

    def _layout_problems(self) -> None:
        self._applying_problems_layout = True
        try:
            self._place_problems_pane()
        finally:
            self._applying_problems_layout = False

    def _place_problems_pane(self) -> None:
        pane = self._problems_pane
        splitter = self._problems_splitter
        handle = splitter.handle(1)
        visible = pane.has_results() and self._problems_state != STATE_CLOSED
        minimized = visible and self._problems_state == STATE_MINIMIZED
        pane.set_minimized(minimized)
        if not visible:
            pane.setMinimumWidth(0)
            pane.setMaximumWidth(0)
            pane.hide()
            handle.hide()
            return
        pane.show()
        handle.show()
        total = max(splitter.width(), 1)
        if minimized:
            pane.setMaximumWidth(STRIP_WIDTH)
            pane.setMinimumWidth(STRIP_WIDTH)
            splitter.setSizes([STRIP_WIDTH, max(0, total - STRIP_WIDTH)])
            return
        pane.setMaximumWidth(16_777_215)
        # While the header shows tabs (Problems and Changes in Compare),
        # never so narrow that they scroll: both labels and counts show
        # whole (#171). Otherwise the floor is MIN_WIDTH.
        floor = max(MIN_WIDTH, pane.tabs_width())
        pane.setMinimumWidth(floor)
        # Shrink toward the floor before the tab strips shed (#91 D2).
        # The saved width stays as the user left it.
        room = total - splitter.handleWidth() - self._panes_full_width()
        width = max(floor, min(self._problems_width, room, total - 240))
        splitter.setSizes([width, max(0, total - width)])

    def _panes_full_width(self) -> int:
        """Input / Output width at which neither tab strip sheds, split evenly."""
        widths = [
            pane.full_strip_width() for pane in (self._input_pane, self._output_pane)
        ]
        splitter = self._splitter
        if splitter is None or splitter.orientation() == Qt.Orientation.Vertical:
            return max(widths)
        return 2 * max(widths) + splitter.handleWidth()

    def _on_problems_splitter_moved(self, pos: int, _index: int) -> None:
        sizes = self._problems_splitter.sizes()
        width = sizes[0] if sizes else pos
        self._remember_problems_width(width)

    def _remember_problems_width(self, width: int) -> None:
        if self._applying_problems_layout:
            return
        if self._problems_state != STATE_OPEN or width < MIN_WIDTH:
            return
        self._problems_width = width
        save_problems_preferences(self._problems_state, width)

    def _order_focus(self) -> None:
        """Set the Tab order from the spec's section 6.

        Toolbar, Input tab strip, Input editor, Input footer, splitter rail,
        Output tab strip, Output editor, Output footer, status bar actions.
        Problems, when open, sits just before the Input editor, so Tab from
        its list still reaches the editor it describes (section 6 does not
        place it). The toolbar keeps its own order and ends at Format. Compare sets its
        own order (section 6 does not cover it).
        """
        if self._compare_on():
            self._order_problems_to_editors()
            return
        chain: list[QWidget] = [
            self._format_button,
            *self._pane_stops(
                self._input_pane, before_editor=self._tab_stops_in(self._problems_pane)
            ),
            self._splitter.handle(1).reset_button,
            *self._pane_stops(self._output_pane),
            *self._status.tab_stops(),
        ]
        for before, after in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(before, after)

    def _order_problems_to_editors(self) -> None:
        """Move from the Problems list to Input, then Output."""
        problems = self._problems_pane.list_widget()
        minimize = self._problems_pane.minimize_button()
        close = self._problems_pane.close_button()
        QWidget.setTabOrder(minimize, close)
        QWidget.setTabOrder(close, problems)
        QWidget.setTabOrder(problems, self._input_pane.editor)
        QWidget.setTabOrder(self._input_pane.editor, self._output_pane.editor)

    def _tab_stops_in(self, container: QWidget) -> list[QWidget]:
        """Tab stops under ``container``, in the order they were built."""
        return [
            widget
            for widget in container.findChildren(QWidget)
            if widget.focusPolicy() & Qt.FocusPolicy.TabFocus
            and widget.window() is self
        ]

    def _pane_stops(
        self, pane: PaneWidget, before_editor: list[QWidget] | None = None
    ) -> list[QWidget]:
        """Tab strip, find bar, editor, empty-state buttons, then footer."""
        empty = (pane.paste_button, pane.open_button)
        footer = (
            pane.footer_paste_button,
            pane.clear_button,
            pane.options_button,
            pane.copy_button,
        )
        return [
            pane.format_combo,
            *pane.find_bar.tab_stops(),
            *(before_editor or []),
            pane.editor,
            *(button for button in empty if button is not None),
            *(button for button in footer if button is not None),
        ]

    def _success_status(self) -> str:
        source = self._format_source.casefold()
        target = self._format_target.casefold()
        if source != target:
            status = "Converted"
        elif target == "yaml":
            status = "Valid YAML"
        elif target == "xml":
            status = "Valid XML"
        elif target == "html":
            # Not "Valid": the HTML check reads the tag structure only (Bill).
            status = "Formatted HTML"
        else:
            status = "Valid JSON"
        if self._format_sorted:
            return f"{status} {SORTED_KEYS_SUFFIX}"
        return status

    def _focus_input(self) -> None:
        editor = self._input_pane.editor
        self.activateWindow()
        editor.setFocus()
        self._active_editor = editor
        self._update_caption()
        self._update_focus_ring()

    def _return_focus_to_input(self) -> None:
        """Focus Input after the dialog that held it has closed.

        A message box clears focus while it is tearing down. Asking on the
        next turn puts the caret back in Input.
        """
        QTimer.singleShot(0, self, self._focus_input)

    def _on_focus_changed(self, _old: QWidget | None, new: QWidget | None) -> None:
        editor = _editor_from(new)
        if editor is not None:
            self._active_editor = editor
            self._update_caption()
            self._sync_undo_actions()
            self._sync_indent_actions()
        self._update_focus_ring()

    def _update_caption(self) -> None:
        if self._active_editor is self._output_pane.editor:
            pane = self._output_pane
        else:
            pane = self._input_pane
        self._editing.setText(_editing_text(pane.title))

    def _update_focus_ring(self) -> None:
        focused = QApplication.focusWidget()
        self._input_pane.set_keyboard_focus(_is_inside(focused, self._input_pane))
        self._output_pane.set_keyboard_focus(_is_inside(focused, self._output_pane))

    def _target_editor(self) -> CodeEditor:
        focused = _editor_from(QApplication.focusWidget())
        if focused is not None:
            return focused
        return self._active_editor

    def _find_pane(self) -> PaneWidget:
        """The pane Find works in: the one with focus, else the last editor's."""
        focused = QApplication.focusWidget()
        for pane in (self._input_pane, self._output_pane):
            if _is_inside(focused, pane):
                return pane
        if self._active_editor is self._output_pane.editor:
            return self._output_pane
        return self._input_pane

    def _open_find(self) -> None:
        self._find_pane().find_bar.open()
        # Clicking a checked Find unchecks it first; the bar is still open.
        self._sync_find_action()

    def _sync_find_action(self, _is_open: bool = False) -> None:
        """Check Find while any find bar is open, whichever way it got open."""
        self._actions.find.setChecked(
            any(bar.is_open() for bar in self.findChildren(FindBar))
        )

    def _open_find_replace(self) -> None:
        """Input's bar with the replace row, whichever pane has focus."""
        self._input_pane.find_bar.open(replace=True)

    def _find_next(self) -> None:
        self._find_pane().find_bar.find_next()

    def _find_previous(self) -> None:
        self._find_pane().find_bar.find_previous()

    def _editors(self) -> tuple[CodeEditor, CodeEditor]:
        return self._input_pane.editor, self._output_pane.editor

    def _sync_undo_actions(self, _available: bool = False) -> None:
        """Enable Undo and Redo from the focused editor's own undo stack.

        Both are greyed out, with the reason, while a Format runs: undo()
        still changes a read-only editor (#222).
        """
        document = self._target_editor().document()
        idle = not self._formatting
        tip = "" if idle else OPEN_WHILE_FORMATTING_TOOLTIP
        for action, available in (
            (self._actions.undo, document.isUndoAvailable()),
            (self._actions.redo, document.isRedoAvailable()),
        ):
            action.setEnabled(idle and available)
            action.setToolTip(tip)

    def _undo(self) -> None:
        if self._formatting:
            return
        self._target_editor().undo()

    def _redo(self) -> None:
        if self._formatting:
            return
        self._target_editor().redo()

    def _cut(self) -> None:
        self._target_editor().cut()

    def _copy(self) -> None:
        self._target_editor().copy()

    def _paste(self) -> None:
        self._target_editor().paste()

    def _paste_input(self) -> None:
        self._input_pane.editor.paste()
        self._input_pane.editor.setFocus()

    def _select_all(self) -> None:
        self._target_editor().selectAll()

    def _indent_lines(self) -> None:
        if self._indent_enabled():
            self._target_editor().indent_lines()

    def _outdent_lines(self) -> None:
        if self._indent_enabled():
            self._target_editor().outdent_lines()

    def _indent_enabled(self) -> bool:
        """Indent and Outdent need text in the focused pane and no job."""
        return not self._formatting and not self._target_editor().document().isEmpty()

    def _sync_indent_actions(self) -> None:
        enabled = self._indent_enabled()
        for action in (self._actions.indent, self._actions.outdent):
            if action.isEnabled() != enabled:
                action.setEnabled(enabled)

    def _clear_input(self) -> None:
        """Empty Input and put the status bar back to its empty state (#91).

        One undo step, so Undo brings the text back. Never while a Format
        runs (#222).
        """
        if self._formatting:
            return
        _replace_as_one_undo(self._input_pane.editor, "")
        self._input_pane.editor.setFocus()
        self._clear_problems()
        self._status.set_counts("")
        self._status.set_state("Ready")

    def _sync_clear_button(self) -> None:
        """Clear needs text in Input and no Format running (#222)."""
        clear_button = self._input_pane.clear_button
        if clear_button is None:
            return
        # Whitespace still needs clearing, so Clear follows the raw text.
        has_text = not self._input_pane.editor.document().isEmpty()
        clear_button.setEnabled(has_text and not self._formatting)
        clear_button.setToolTip(
            OPEN_WHILE_FORMATTING_TOOLTIP if self._formatting else ""
        )

    def can_open(self) -> bool:
        """True when a file may replace the source pane's text now.

        Never while a format job runs, a file is loading, or a sheet is up.
        Menu, shortcut, button, Open Recent, and drop all ask this.
        """
        return not (
            self._formatting
            or self._loading_path is not None
            or self._replace_box is not None
            or self._size_warning is not None
        )

    def open_path(
        self,
        path: Path,
        *,
        of_files: int = 1,
        loaded: LoadedDocument | None = None,
    ) -> None:
        """Load ``path`` into the source pane. Opening never formats.

        Every way of opening a file comes through here. Unsaved edits are
        confirmed first. ``of_files`` counts a drop of several files, of
        which ``path`` is the first and the only one opened (#86).
        ``loaded`` is the file when the caller has read it already, as
        Compare does to check it first; it is not read again.
        """
        if not self.can_open():
            return
        pane = self._source_pane()
        if input_needs_replace(pane.editor.raw_text(), pane.document):
            self._ask_replace_input(path, of_files, loaded)
            return
        self._start_loading(path, of_files, loaded)

    def cancel_open(self) -> None:
        """Drop the file being read. The read itself runs to its end."""
        if self._loading_path is None:
            return
        self._open_job += 1
        self._open_reveal_timer.stop()
        self._loading_path = None
        self._status.set_busy(Busy.IDLE)
        self._sync_format_button()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        self._follow_file_drag(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        self._follow_file_drag(event)

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._source_pane().set_drop_highlight(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        """Open the first dropped file. A format in progress refuses it."""
        self._source_pane().set_drop_highlight(False)
        files = dropped_files(event.mimeData())
        if not files or not (self.can_open() or self._formatting):
            event.ignore()
            return
        event.acceptProposedAction()
        if self._formatting:
            self._status.set_state(DROP_WHILE_FORMATTING_TEXT)
            return
        self.open_path(files[0], of_files=len(files))

    def _follow_file_drag(self, event: QDragMoveEvent) -> None:
        """Take a file anywhere in the window and outline the source pane.

        Every drop opens into the source pane, so it is outlined wherever
        the file is. While a format runs the drag is still taken, so the
        drop can say why it was refused, but the pane gets no outline (#86).
        """
        pane = self._source_pane()
        files = dropped_files(event.mimeData())
        if not files or not (self.can_open() or self._formatting):
            pane.set_drop_highlight(False)
            event.ignore()
            return
        event.acceptProposedAction()
        pane.set_drop_highlight(self.can_open())

    def _source_pane(self) -> PaneWidget:
        """The pane Open fills: the one whose spec is a source (#73)."""
        for pane in (self._input_pane, self._output_pane):
            if pane.spec.kind is PaneKind.SOURCE:
                return pane
        raise AssertionError("no source pane")

    def _open_file(self) -> None:
        if not self.can_open():
            return
        chosen = self._choose_open_path()
        if chosen is None:
            self._return_focus_to_input()
            return
        save_last_open_dir(chosen.parent)
        self.open_path(chosen)

    def _choose_open_path(self) -> Path | None:
        filename, _selected = QFileDialog.getOpenFileName(
            self,
            OPEN_DIALOG_CAPTION,
            load_last_open_dir(),
            OPEN_FILE_FILTER,
        )
        if not filename:
            return None
        return Path(filename)

    def _ask_replace_input(
        self, path: Path, of_files: int = 1, loaded: LoadedDocument | None = None
    ) -> None:
        """Ask before replacing unsaved Input. Cancel leaves it unchanged."""
        box = QMessageBox(self)
        box.setObjectName("replaceInput")
        # QMessageBox drops its title on macOS; keep one for screen readers.
        QWidget.setWindowTitle(box, "Galley")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(replace_input_text(path.name))
        replace = box.addButton(REPLACE_BUTTON, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        replace.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        cancel.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        QWidget.setTabOrder(replace, cancel)
        box.setDefaultButton(replace)
        box.setEscapeButton(cancel)
        self._replace_box = box
        self._sync_open_actions()

        def _choose() -> None:
            accepted = box.clickedButton() is replace
            self._replace_box = None
            box.deleteLater()
            self._sync_open_actions()
            if not accepted or not self.can_open():
                self._return_focus_to_input()
                return
            self._start_loading(path, of_files, loaded)

        box.finished.connect(_choose)
        box.open()

    def _start_loading(
        self, path: Path, of_files: int = 1, loaded: LoadedDocument | None = None
    ) -> None:
        """Read ``path`` off the UI thread. Open and Format wait for it.

        A file already ``loaded`` skips the read and is applied now.
        """
        self._opened_status_timer.stop()
        self._open_job += 1
        self._loading_path = path
        self._loading_of_files = of_files
        self._sync_format_button()
        self.open_started.emit()
        if loaded is not None:
            self._on_file_read(self._open_job, loaded)
            return
        self._open_reveal_timer.start(OPEN_REVEAL_MS)
        self._reader.read(self._open_job, path)

    def _show_opening(self) -> None:
        path = self._loading_path
        if path is None:
            return
        self._status.set_busy(Busy.SPINNER, OPENING_ACCESSIBLE_NAME)
        self._status.set_state(opening_text(path.name), str(path))

    def _on_file_read(self, job: int, result: object) -> None:
        path = self._loading_path
        if job != self._open_job or path is None:
            return
        self._open_reveal_timer.stop()
        self._loading_path = None
        self._status.set_busy(Busy.IDLE)
        self._sync_format_button()
        if isinstance(result, LoadError):
            self._status.set_state(open_error_text(path.name, result), str(path))
            self.open_failed.emit(result.kind.value, path.name)
            self._return_focus_to_input()
            return
        if isinstance(result, LoadedDocument):
            self._apply_opened_file(path, result)

    def _apply_opened_file(self, path: Path, loaded: LoadedDocument) -> None:
        """Put the text in the source pane as one undo step.

        The output and the Problems pane are cleared. Format's size answer
        is left alone; Format asks for itself.
        """
        pane = self._source_pane()
        editor = pane.editor
        _replace_as_one_undo(editor, loaded.text)
        cursor = editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        editor.setTextCursor(cursor)
        # Output's own editor, even while Compare shows Right in its place.
        self._output_pane.own_editor.clear()
        self._clear_problems()
        if loaded.fmt is not None:
            _set_format(pane, loaded.fmt)
        document = InputDocument(
            path, editor.raw_text(), loaded.had_bom, loaded.newline
        )
        pane.set_document(document)
        self.setWindowTitle(input_window_title(path.name))
        self.setWindowFilePath(str(path))
        status = opened_text(path.name, si_size(loaded.size))
        if self._loading_of_files > 1:
            status = opened_first_text(self._loading_of_files)
        self._opened_status = status
        self._status.set_state(status, str(path))
        self._opened_status_timer.start(OPENED_STATUS_MS)
        self.open_finished.emit(document)
        self._return_focus_to_input()

    def _remember_recent(self, document: InputDocument) -> None:
        remember_recent_file(document.path)
        self._recent_menu.rebuild()

    def _clear_opened_status(self) -> None:
        if self._formatting or self._status.state_text() != self._opened_status:
            return
        self._status.set_state("Ready")

    def _sync_open_actions(self) -> None:
        """Block Open while a file loads or a format runs, and say why."""
        action = self._actions.open_file
        if is_unbuilt(action):
            return
        available = self.can_open()
        action.setEnabled(available)
        action.setToolTip(OPEN_WHILE_FORMATTING_TOOLTIP if self._formatting else "")
        recent = self._recent_menu.menuAction()
        recent.setEnabled(available)
        recent.setToolTip(action.toolTip())
        open_button = self._source_pane().open_button
        if open_button is not None:
            open_button.setEnabled(available)
            open_button.setToolTip(action.toolTip())

    def _copy_output(self) -> None:
        text = self._output_pane.editor.raw_text()
        QApplication.clipboard().setText(text)

    def _copy_as(self, mode: CopyAsMode) -> None:
        """Copy Output, or its selection, as ``mode``. Output is not changed.

        Original is the unmasked text as it is. Masked and Random fake are
        built from it on the worker, unless it is tiny.
        """
        if not self._copy_as_available():
            return
        text = self._copy_as_source()
        fmt = self._output_pane.format_name()
        if mode == "original" or _utf8_size(text) < copy_as_inline_limit(fmt):
            self._apply_copy_as(run_copy_as(CopyAsJob(0, text, fmt, mode)))
            return
        self._session.start()
        job_id = self._session.submit_copy_as(text, fmt, mode)
        if job_id is None:
            self._status.set_state(COPY_AS_FAILED_MESSAGE)
            return
        self._copy_as_job = job_id
        self._copy_as_started_s = _monotonic()
        self._copy_as_reveal_timer.start(SPINNER_REVEAL_MS)
        self._sync_format_button()

    def _copy_as_source(self) -> str:
        """The unmasked Output text Copy As starts from: the selection, or all.

        Output never shows masked text yet. When the masking view ships,
        this must keep returning the unmasked text (#66).
        """
        editor = self._output_pane.editor
        cursor = editor.textCursor()
        if cursor.hasSelection():
            return raw_text(cursor.selection())
        return editor.raw_text()

    def _show_copying(self) -> None:
        """Show the spinner, then the bar with Cancel, on Format's timings."""
        if self._copy_as_job is None:
            return
        if _reveal_due(PROGRESS_BAR_REVEAL_MS, self._copy_as_started_s):
            self._status.set_busy(
                Busy.PROGRESS, COPY_AS_BUSY_NAME, COPY_AS_PROGRESS_NAME
            )
        else:
            self._status.set_busy(Busy.SPINNER, COPY_AS_BUSY_NAME)
            remaining = PROGRESS_BAR_REVEAL_MS - _elapsed_ms(self._copy_as_started_s)
            self._copy_as_reveal_timer.start(max(0, int(remaining)))
        self._status.set_state(COPY_AS_BUSY_MESSAGE)

    def _cancel_copy_as(self) -> None:
        """Drop the copy and kill the worker. The clipboard is not touched."""
        self._end_copy_as_job()
        self._status.set_state(COPY_CANCELED_MESSAGE)
        self._session.cancel()

    def _on_copy_as_finished(self, job_id: int, result: object) -> None:
        if job_id != self._copy_as_job:
            return
        self._end_copy_as_job()
        if isinstance(result, CopyAsResult):
            self._apply_copy_as(CopyAsEvent(job_id, result))

    def _on_copy_as_failed(self, job_id: int, failure: object) -> None:
        if job_id != self._copy_as_job:
            return
        self._end_copy_as_job()
        if isinstance(failure, CopyAsFailureEvent):
            self._apply_copy_as(failure)

    def _end_copy_as_job(self) -> None:
        self._copy_as_job = None
        self._copy_as_reveal_timer.stop()
        self._status.set_busy(Busy.IDLE)
        self._sync_format_button()

    def _apply_copy_as(self, event: CopyAsEvent | CopyAsFailureEvent) -> None:
        """Put a finished copy on the clipboard. A failure leaves it alone."""
        if isinstance(event, CopyAsEvent):
            result = event.result
            QApplication.clipboard().setText(result.text)
            self._status.set_state(copied_text(result.mode, result.count))
            return
        # Never show the error itself: it can quote the Output.
        self._status.set_state(COPY_AS_FAILED_MESSAGE)

    def _copy_as_available(self) -> bool:
        """Copy As needs Output text and no running Format or Copy As job."""
        return (
            self._output_pane.editor.document().characterCount() > 1
            and not self._formatting
            and self._copy_as_job is None
        )

    def _sync_copy_as_actions(self) -> None:
        reason = self._not_available_reason()
        available = self._copy_as_available() and not reason
        menu_action = self._copy_as_menu.menuAction()
        for item in (*self._actions.copy_as_actions().values(), menu_action):
            if item.isEnabled() != available:
                item.setEnabled(available)
            set_not_available(item, reason)

    def _set_word_wrap(self, checked: bool) -> None:
        mode = (
            CodeEditor.LineWrapMode.WidgetWidth
            if checked
            else CodeEditor.LineWrapMode.NoWrap
        )
        for editor in self._editors():
            editor.setLineWrapMode(mode)

    def _set_show_whitespace(self, checked: bool) -> None:
        """Record the View choice. Each editor shows dots when its lines allow."""
        for editor in self._editors():
            editor.set_whitespace_wanted(checked)

    def _set_syntax_colors(self, checked: bool) -> None:
        """Record whether colors are wanted; the editors gate very long lines.

        There is no View toggle yet. The long-line notice's "Turn on anyway"
        will call this with True.
        """
        for editor in self._editors():
            editor.set_syntax_colors_wanted(checked)

    def _choose_font(self) -> None:
        """Choose Font…: the font dialog, monospace families only.

        A proportional pick, which the native macOS panel would allow,
        leaves the font as it is.
        """
        options = QFontDialog.FontDialogOption.MonospacedFonts
        if not CHOOSE_FONT_NATIVE:
            options |= QFontDialog.FontDialogOption.DontUseNativeDialog
        ok, font = QFontDialog.getFont(
            self._editor_font.font(), self, CHOOSE_FONT_TITLE, options
        )
        family = font.family()
        if not ok or not is_monospace_family(family):
            return
        self._editor_font.set_family(family)
        if CHOOSE_FONT_SETS_SIZE and font.pointSize() > 0:
            self._editor_font.set_size(clamp_size(font.pointSize()))

    def _apply_editor_font(self) -> None:
        """Give both editors and their gutters the View › Font choice.

        The find fields and the Changes pane keep their own fonts. Only
        layout reruns; syntax colors are kept.
        """
        fonts = self._editor_font
        font = fonts.font()
        for editor in self._editors():
            editor.setFont(font)
            editor.refresh_gutter()
        actions = self._actions
        picked = fonts.picked_family()
        actions.picked_font.setText(picked.replace("&", "&&"))
        actions.picked_font.setVisible(bool(picked))
        if fonts.family():
            actions.picked_font.setChecked(True)
        else:
            actions.default_font.setChecked(True)
        size = fonts.size()
        actions.bigger.setEnabled(size < MAX_SIZE)
        actions.smaller.setEnabled(size > MIN_SIZE)
        actions.actual_size.setEnabled(size != DEFAULT_SIZE)

    def _set_full_screen(self, checked: bool) -> None:
        if checked == self.isFullScreen():
            return
        if checked:
            self.showFullScreen()
        else:
            self.showNormal()

    def _on_format_action_enabled(self, _enabled: bool) -> None:
        self._sync_format_button()

    def _sync_format_button(self, text: str | None = None) -> None:
        """Block Format, Minify, Convert, Escape, and Unescape for the whole job.

        The button keeps its full accent face while working and reads
        ``Formatting…`` (spec §5.2). A Minify job leaves it idle and greyed
        out; the Minify button shows the busy state instead. The disabled
        actions block re-entry.
        ``text`` is the input when the caller already has it; copying a
        long document out of the editor is not free.
        """
        if text is None:
            text = self._input_pane.editor.toPlainText()
        has_input = not _is_blank(text)
        loading = self._loading_path is not None
        # A large Copy As holds the worker, so Format waits for it.
        copying = self._copy_as_job is not None
        available = has_input and not self._formatting and not loading
        available = available and not copying
        action = self._actions.format
        if action.isEnabled() != available:
            action.setEnabled(available)
        self._input_pane.find_bar.set_replace_blocked(self._formatting or loading)
        button = self._format_button
        # A Minify or Validate job is busy on its own button; Format stays
        # idle and greyed out.
        minifying = self._formatting and self._format_minify
        validating = self._formatting and self._format_validate
        formatting = self._formatting and not minifying and not validating
        button.setEnabled(
            ((has_input and not copying) or formatting)
            and not minifying
            and not validating
        )
        if formatting:
            button.setText(FORMATTING_MESSAGE)
            button.setAccessibleName(FORMATTING_MESSAGE)
            button.setAccessibleDescription(FORMAT_BUSY_DESCRIPTION)
            button.setToolTip(FORMAT_BUSY_TOOLTIP)
            button.setCursor(Qt.CursorShape.BusyCursor)
        else:
            button.setText(self._format_idle_text)
            button.setAccessibleName(FORMAT_ACCESSIBLE_NAME)
            button.setAccessibleDescription("")
            button.setToolTip(self._format_idle_tooltip if has_input else INPUT_EMPTY)
            button.unsetCursor()
        reason = self._not_available_reason()
        actions = self._actions
        for item in (
            actions.convert_python,
            actions.escape_string,
            actions.unescape_string,
        ):
            item.setEnabled(available and not reason)
            set_not_available(item, reason)
        actions.sort_keys.setEnabled(not reason)
        set_not_available(actions.sort_keys, self._sort_keys_reason())
        minify_reason = self._minify_reason()
        actions.minify.setEnabled(available and not minify_reason)
        set_not_available(actions.minify, minify_reason)
        if minifying:
            set_busy(actions.minify, MINIFY_BUSY_TOOLTIP, MINIFY_BUSY_DESCRIPTION)
        else:
            set_busy(actions.minify, "", "")
        validate_reason = self._validate_reason(text)
        actions.validate.setEnabled(available and not validate_reason)
        set_not_available(actions.validate, validate_reason)
        if validating:
            set_busy(actions.validate, VALIDATE_BUSY_TOOLTIP, VALIDATE_BUSY_DESCRIPTION)
        else:
            set_busy(actions.validate, "", "")
        self._toolbar.sync_not_available()
        self._sync_open_actions()
        self._sync_fold_actions()
        self._sync_copy_as_actions()
        self._sync_indent_actions()

    def _sync_fold_actions(self) -> None:
        """Fold commands work on Output while it has blocks and no job runs."""
        editor = self._output_pane.editor
        foldable = editor.has_fold_ranges()
        actions = self._actions
        for action in (actions.fold, actions.unfold):
            action.setEnabled(foldable and not self._formatting)
        for action, keys in (
            (actions.expand_all, EXPAND_ALL),
            (actions.collapse_all, COLLAPSE_ALL),
        ):
            action.setEnabled(foldable and not self._formatting)
            if foldable:
                tip = f"{action.text()} blocks in Output ({chord_text(keys)})"
            else:
                tip = f"{action.text()}: {NOTHING_TO_FOLD}"
            if action.toolTip() != tip:
                action.setToolTip(tip)
        description = ""
        if foldable:
            description = (
                f"Fold ({chord_text(FOLD)}) and Unfold ({chord_text(UNFOLD)}) "
                "act on the line with the caret."
            )
        if editor.accessibleDescription() != description:
            editor.setAccessibleDescription(description)

    def _expand_all(self) -> None:
        count = self._output_pane.editor.expand_all()
        self._status.set_state(f"Expanded {_blocks(count)}")

    def _collapse_all(self) -> None:
        count = self._output_pane.editor.collapse_all()
        self._status.set_state(f"Collapsed {_blocks(count)}")

    def _announce_fold(self, item: object, folded: bool) -> None:
        """Say what a fold did in the status bar, which screen readers read."""
        if isinstance(item, FoldRange):
            self._status.set_state(fold_status_text(item, folded))

    def _sync_input_state(self) -> None:
        editor = self._input_pane.editor
        text = editor.toPlainText()
        empty = _is_blank(text)
        if empty:
            self._size_warning_accepted = False
        self._sync_format_button(text)
        self._sync_clear_button()
        self._input_pane.set_empty_visible(empty)
        if empty:
            self._input_pane.count_label.setText("Empty")
            return
        self._input_pane.count_label.setText(
            f"{_line_label(editor.blockCount())} · {_character_label(len(text))}"
        )

    def _sync_output_state(self) -> None:
        editor = self._output_pane.editor
        text = editor.toPlainText()
        empty = text == ""
        copy_button = self._output_pane.copy_button
        if copy_button is not None:
            copy_button.setEnabled(not empty)
        self._sync_copy_as_actions()
        self._sync_indent_actions()
        self._output_pane.set_empty_visible(empty)
        if self._result_direction and self._output_pane.own_editor.document().isEmpty():
            self._show_result_direction("")
        if self._result_action and self._output_pane.own_editor.document().isEmpty():
            self._forget_result()
        if empty:
            self._output_pane.count_label.setText("")
            return
        if self._stale_cue_shown():
            self._output_pane.count_label.setText("Last good result")
            return
        self._output_pane.count_label.setText(_line_label(editor.blockCount()))

    # --- Stale output (#91 D2) ---------------------------------------------

    def _record_result(
        self, action: str, settings: tuple[str, str, bool, str] | None
    ) -> None:
        """Output now holds a result ``action`` made with ``settings``.

        ``settings`` is what the command read when it started. If a control
        changed while it ran, Output is stale as soon as it lands (Erik).
        """
        self._result_action = action
        self._result_settings = settings or self._result_inputs()
        self._result_status = self._status.state_text()
        self._result_made = QDateTime.currentDateTime()
        self._stale = False
        self._stale_banner = ""
        self._sync_stale_cue()
        self._on_result_setting_changed()

    def _forget_result(self) -> None:
        """Output is empty, so there is no result to be stale."""
        self._result_action = ""
        self._result_settings = None
        self._stale = False
        self._stale_banner = ""
        self._sync_stale_cue()

    def _result_inputs(self) -> tuple[str, str, bool, str]:
        """The settings Format reads: both pickers, Sort keys and Indent."""
        return (
            self._input_pane.format_name(),
            self._output_pane.format_name(),
            self._actions.sort_keys.isChecked(),
            self._toolbar.indent_choice(),
        )

    def _on_input_edited(self) -> None:
        self._status.set_convert_offer(False)
        self._mark_stale()

    def _on_result_setting_changed(self, *_args: object) -> None:
        """A picker, Sort keys or Indent changed. Compare's swaps don't count."""
        if self._compare_on() or not self._result_action:
            return
        if self._result_inputs() != self._result_settings:
            self._mark_stale()

    def _mark_stale(self) -> None:
        """Output no longer matches. It stays stale until the next good run (Q2).

        Only a success status turns into Ready. A problem count, a busy or
        Cancel status stays (Bill, Q3).
        """
        if not self._result_action or self._stale:
            return
        self._stale = True
        if not self._formatting and self._status.state_text() == self._result_status:
            self._status.set_state("Ready")
        self._sync_stale_cue()

    def _show_stale_banner(self) -> None:
        """A Format failed while Output holds an earlier result: the 6a banner."""
        if not self._result_action or self._format_minify or self._format_validate:
            return
        now = QDateTime.currentDateTime()
        self._stale = True
        self._stale_banner = banner_text(
            stale_when(self._result_made, now, QLocale.system())
        )
        self._sync_stale_cue()
        # Announced once, when it appears (Bill, Q6). The tag never is.
        self._status.announce(self._stale_banner)

    def _stale_cue_shown(self) -> bool:
        """Compare replaces Output, so the cue waits until it ends (Bill, Q1)."""
        return self._stale and not self._compare_on()

    def _compare_on(self) -> bool:
        compare = getattr(self, "_compare", None)
        return compare is not None and compare.is_on()

    def _sync_stale_cue(self) -> None:
        shown = self._stale_cue_shown()
        tip = stale_tooltip(self._result_action or "Format")
        if self._output_pane.set_stale(shown, tip):
            # The tag widens the strip, so Problems may give way (#91 D2).
            self._layout_problems()
        self._output_pane.set_stale_banner(self._stale_banner if shown else "")
        self._sync_output_state()

    def _not_available_reason(self) -> str:
        """Why the JSON and YAML commands are greyed out, or "" (B2 on #63).

        They read and write values, so they apply only while the Input
        format loads to a value. XML doesn't.
        """
        fmt = format_named(self._input_pane.format_name())
        return "" if fmt.loads_to_value else not_available_text(fmt.label)

    def _sort_keys_reason(self) -> str:
        """Why Sort keys is greyed out, or "". XML has no keys to sort."""
        fmt = format_named(self._input_pane.format_name())
        if fmt.loads_to_value:
            return ""
        return SORT_KEYS_NOT_APPLICABLE.format(label=fmt.label)

    def _minify_reason(self) -> str:
        """Why Minify is greyed out, or "". It reads JSON only (Bill)."""
        fmt = format_named(self._input_pane.format_name())
        return "" if fmt.name == "json" else MINIFY_NOT_AVAILABLE

    def _validate_reason(self, text: str | None = None) -> str:
        """Why Validate is greyed out, or "". HTML and empty Input can't be."""
        if text is None:
            text = self._input_pane.editor.toPlainText()
        if _is_blank(text):
            return VALIDATE_EMPTY
        fmt = format_named(self._input_pane.format_name())
        return "" if fmt.name in ("json", "yaml", "xml") else VALIDATE_NOT_AVAILABLE

    def _follow_input_format(self) -> None:
        """Offer in Output only what the Input format writes (B1 on #63).

        XML Input offers and selects XML alone. Back on JSON or YAML, Output
        offers both again and returns to the last one it showed.
        """
        source = format_named(self._input_pane.format_name())
        labels = tuple(fmt.label for fmt in targets_for(source.name))
        current = self._last_value_output if source.loads_to_value else source.label
        self._output_pane.set_format_choices(labels, current)
        self._sync_format_button()

    def _remember_output_format(self, label: str) -> None:
        fmt = format_named(label)
        if fmt.loads_to_value:
            self._last_value_output = fmt.label
        keys = "" if fmt.loads_to_value else fmt.label
        self._output_pane.find_bar.set_keys_only_unavailable(keys)

    def _show_result_direction(self, direction: str) -> None:
        """Name the direction of the result just written to Output.

        Format, Minify, Escape as String and Unescape String name the
        formats they read and wrote. Convert from Python names Python as its
        source (Bill, #91 and #207). "" makes the label follow the pickers.
        """
        self._result_direction = direction
        self._sync_direction()

    def _sync_direction(self) -> None:
        """Show the direction of the result in Output (#91 D4).

        A picker change after a result leaves it: Output still holds that
        result. While Output is empty, the label follows the pickers.
        """
        direction = self._result_direction
        if not direction or self._output_pane.own_editor.document().isEmpty():
            left = self._input_pane.format_name()
            right = self._output_pane.format_name()
            direction = f"{left} → {right}"
        self._status.set_info(direction)


def _is_blank(text: str) -> bool:
    """True for empty or whitespace-only input. Both count as empty (#91)."""
    return text.strip() == ""


def _set_format(pane: PaneWidget, name: str) -> None:
    combo = pane.format_combo
    index = combo.findText(name)
    if index >= 0:
        combo.setCurrentIndex(index)


def _platform_name() -> str:
    return QApplication.platformName()


def _shows_own_full_screen_item(platform: str | None = None) -> bool:
    """Whether View gets Galley's own Enter Full Screen item (#91).

    macOS adds its own item to any menu titled View once the window can go
    full screen, so cocoa would show two. There the system item stands in
    (^⌘F still works). Offscreen and every other platform keep the spec's
    action. Only a real macOS run shows the system item: check it by hand.
    """
    name = _platform_name() if platform is None else platform
    return name != "cocoa"


def _add_menu(bar: QMenuBar, title: str) -> QMenu:
    menu = bar.addMenu(title)
    menu.setObjectName("menu" + title.replace(" ", ""))
    return menu


def _monotonic() -> float:
    return time.monotonic()


def _elapsed_ms(started_s: float) -> float:
    return (_monotonic() - started_s) * 1000


def _reveal_due(delay_ms: int, started_s: float) -> bool:
    if delay_ms <= 0:
        return True
    return _elapsed_ms(started_s) >= delay_ms


def _formatting_status(elapsed_ms: float, busy: str = FORMATTING_MESSAGE) -> str:
    if elapsed_ms < ELAPSED_STATUS_MS:
        return busy
    total_seconds = int(elapsed_ms // 1000)
    minutes, seconds = divmod(total_seconds, 60)
    return f"{busy} {minutes}:{seconds:02d}"


def _utf8_size(text: str) -> int:
    return len(text.encode("utf-8"))


def _busy_progress_bytes(source: str, text: str) -> tuple[int, int]:
    fmt = format_named(source)
    if fmt is YAML:
        if _has_tab(text):
            return YAML_TAB_BUSY_BYTES, YAML_TAB_PROGRESS_BYTES
        return YAML_BUSY_BYTES, YAML_PROGRESS_BYTES
    if fmt is XML:
        return XML_BUSY_BYTES, XML_PROGRESS_BYTES
    if fmt is HTML:
        return HTML_BUSY_BYTES, HTML_PROGRESS_BYTES
    return JSON_BUSY_BYTES, JSON_PROGRESS_BYTES


def _warning_bytes(source: str) -> int:
    fmt = format_named(source)
    if fmt is XML:
        return XML_WARNING_BYTES
    if fmt is HTML:
        return HTML_WARNING_BYTES
    if fmt is YAML:
        return YAML_WARNING_BYTES
    return JSON_WARNING_BYTES


def _format_limit_bytes(source: str) -> int | None:
    """The size Format refuses ``source`` above, or None for no limit."""
    if format_named(source) in (XML, HTML):
        return MARKUP_FORMAT_LIMIT_BYTES
    return None


# Largest first, so a value that rounds to 1000 of a unit can step up.
_SI_UNITS: tuple[tuple[int, str], ...] = (
    (1_000_000_000_000, "TB"),
    (1_000_000_000, "GB"),
    (_SI_MB, "MB"),
    (_SI_KB, "KB"),
)


def si_size(num_bytes: int) -> str:
    """Return ``num_bytes`` in SI units, one decimal from KB up, such as ``1.2 MB``.

    Every KB and larger value shows one decimal, so a size that rounds to a
    whole number reads the same as that number (``3.0 MB``, not ``3 MB``).
    Rounding to 1000 of a unit rolls over to the next (999,999 bytes is
    ``1.0 MB``). Bytes under 1 KB stay whole numbers, such as ``999 B``.
    Halves round away from zero.
    """
    return _si_label(num_bytes, round_up=False)


def si_size_up(num_bytes: int) -> str:
    """``num_bytes`` in SI units like :func:`si_size`, rounded up, never down.

    Rounds up, so 2,048,023 bytes reads ``2.1 MB`` and a file over a 2 MB
    limit never reads as exactly the limit (Bill, #148). An exact size uses
    the same one decimal, such as ``3.3 MB`` or ``250.0 KB``. Rounding up
    to 1000 of a unit rolls over, as in :func:`si_size`.
    """
    return _si_label(num_bytes, round_up=True)


def si_limit(num_bytes: int) -> str:
    """A size limit in SI units, whole when it lands on a whole unit.

    ``2_000_000`` bytes reads ``2 MB``. A value that is not a whole number
    of its unit uses :func:`si_size`.
    """
    if num_bytes < _SI_KB:
        return si_size(num_bytes)
    for scale, label in _SI_UNITS:
        if num_bytes < scale:
            continue
        if num_bytes % scale == 0:
            return f"{num_bytes // scale} {label}"
        return si_size(num_bytes)
    return si_size(num_bytes)


def _si_label(num_bytes: int, *, round_up: bool) -> str:
    """One decimal from KB up. 1000.0 of a unit is 1.0 of the next unit."""
    if num_bytes < _SI_KB:
        return f"{num_bytes} B"
    for index, (scale, label) in enumerate(_SI_UNITS):
        if num_bytes < scale:
            continue
        if round_up:
            tenths = -(-num_bytes * 10 // scale)
        else:
            tenths = (num_bytes * 10 + scale // 2) // scale
        if tenths >= 10_000 and index > 0:
            return f"1.0 {_SI_UNITS[index - 1][1]}"
        whole, frac = divmod(tenths, 10)
        return f"{whole}.{frac} {label}"
    return f"{num_bytes} B"


def _replace_as_one_undo(editor: CodeEditor, text: str) -> None:
    """Replace the whole document as a single undo step."""
    cursor = editor.textCursor()
    cursor.beginEditBlock()
    cursor.select(QTextCursor.SelectionType.Document)
    cursor.insertText(text)
    cursor.endEditBlock()
    editor.setTextCursor(cursor)


def _capture_editor(editor: CodeEditor) -> _EditorView:
    cursor = editor.textCursor()
    return _EditorView(
        cursor.position(),
        cursor.anchor(),
        editor.verticalScrollBar().value(),
        editor.horizontalScrollBar().value(),
    )


def _restore_editor(editor: CodeEditor, view: _EditorView) -> None:
    cursor = QTextCursor(editor.document())
    cursor.setPosition(view.anchor)
    cursor.setPosition(view.position, QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(cursor)
    editor.verticalScrollBar().setValue(view.vertical)
    editor.horizontalScrollBar().setValue(view.horizontal)


def _editing_text(title: str) -> str:
    return f"Editing <b>{html.escape(title)}</b>"


def _editor_from(widget: QWidget | None) -> CodeEditor | None:
    while widget is not None:
        if isinstance(widget, CodeEditor):
            return widget
        widget = widget.parentWidget()
    return None


def _is_inside(widget: QWidget | None, ancestor: QWidget) -> bool:
    while widget is not None:
        if widget is ancestor:
            return True
        widget = widget.parentWidget()
    return False


def _blocks(count: int) -> str:
    return f"{count} block" if count == 1 else f"{count} blocks"


def _line_label(count: int) -> str:
    word = "line" if count == 1 else "lines"
    return f"{count:,} {word}"


def _character_label(count: int) -> str:
    word = "character" if count == 1 else "characters"
    return f"{count:,} {word}"
