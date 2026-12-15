"""The Changes pane's disclosure arrow and child indent scale with the font
(#220). The arrow is read from the polygon the delegate draws, so these
check geometry, not glyph shapes.
"""

import json
from unittest import mock

import pytest
from PySide6.QtGui import QFont, QFontMetrics

from galley.app import changes_pane as changes_pane_module
from galley.app.changes_pane import ChangesPane
from galley.app.theme import contrast_ratio
from galley.core import diff as diff_module
from galley.core.compare_report import ChangeRow, build_report
from galley.core.diff import diff_with_pairs, load_document

_LEFT = {"name": "Ada", "users": [1, 2, 3, 4, 5, 6], "zip": 1}
_RIGHT = {"name": "Bo", "users": [1, 9, 9, 4, 9, 9, 7], "zip": 2}
# Row 2 is the first group; its children are rows 3 and 4 once expanded.
_GROUP_ROW = 2
_CHILD_ROW = 3


def _report():
    left_doc = load_document(json.dumps(_LEFT, indent=2), "json")
    right_doc = load_document(json.dumps(_RIGHT, indent=2), "json")
    with mock.patch.object(diff_module, "ALIGN_BUDGET", 0):
        result, pairs = diff_with_pairs(left_doc, right_doc)
    return build_report(result, left_doc, right_doc, pairs)


class _PolygonSpy:
    """Forwards to the real painter and keeps each polygon drawn."""

    def __init__(self, painter, polygons: list) -> None:
        self._painter = painter
        self._polygons = polygons

    def drawPolygon(self, polygon, *args) -> None:
        self._polygons.append(
            [(polygon.at(i).x(), polygon.at(i).y()) for i in range(polygon.size())]
        )
        self._painter.drawPolygon(polygon, *args)

    def __getattr__(self, name):
        return getattr(self._painter, name)


class _Painted:
    """What one paint of the list recorded."""

    def __init__(self) -> None:
        self.arrow_args: list[tuple] = []
        self.polygons: list[list[tuple[float, float]]] = []
        self.glyph_columns: list[tuple[str, int]] = []


def _pane(qtbot, pixel_size: int | None, *, selected: bool, expanded: bool):
    pane = ChangesPane()
    qtbot.addWidget(pane)
    pane.resize(1400, 700)
    pane.set_report(_report())
    view = pane.list_view()
    if pixel_size is not None:
        font = QFont(view.font())
        font.setPixelSize(pixel_size)
        view.setFont(font)
    pane.model().set_expanded(_GROUP_ROW, expanded)
    pane.show()
    qtbot.waitExposed(pane)
    view.select_row(_GROUP_ROW if selected else 0)
    return pane


def _paint(pane: ChangesPane, monkeypatch) -> _Painted:
    painted = _Painted()
    arrow = changes_pane_module._paint_arrow
    draw = changes_pane_module._draw

    def record_arrow(painter, *args, **kwargs) -> None:
        painted.arrow_args.append((args, kwargs))
        arrow(_PolygonSpy(painter, painted.polygons), *args, **kwargs)

    def record_draw(painter, x, rect, width, text, **kwargs) -> None:
        painted.glyph_columns.append((text, x))
        draw(painter, x, rect, width, text, **kwargs)

    monkeypatch.setattr(changes_pane_module, "_paint_arrow", record_arrow)
    monkeypatch.setattr(changes_pane_module, "_draw", record_draw)
    pane.list_view().viewport().grab()
    return painted


def _box_of(polygon: list[tuple[float, float]], *, expanded: bool):
    """The 10-grid box a triangle was scaled from: ``(left, top, size)``.

    Collapsed points span x 3..8 and y 1..9 of the grid; expanded span
    x 1..9 and y 3..8. Eight grid units run the long way in both."""
    xs = [x for x, _y in polygon]
    ys = [y for _x, y in polygon]
    if expanded:
        unit = (max(xs) - min(xs)) / 8
        return min(xs) - unit, min(ys) - 3 * unit, 10 * unit
    unit = (max(ys) - min(ys)) / 8
    return min(xs) - 3 * unit, min(ys) - unit, 10 * unit


def _expected_box(font: QFont) -> int:
    rule = max(10, round(QFontMetrics(font).capHeight()))
    return min(rule, changes_pane_module.glyph_width(font))


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("pixel_size", [13, 24, 40])
@pytest.mark.parametrize("expanded", [False, True])
def test_the_arrow_box_follows_the_font_and_is_centered(
    qtbot, monkeypatch, install_scheme, scheme: str, pixel_size: int, expanded: bool
) -> None:
    install_scheme(scheme)
    pane = _pane(qtbot, pixel_size, selected=False, expanded=expanded)
    font = pane.list_view().font()
    assert changes_pane_module.arrow_box(font) == _expected_box(font)
    painted = _paint(pane, monkeypatch)
    assert len(painted.polygons) == 2  # two groups; the first is under test
    (args, _kwargs) = painted.arrow_args[0]
    rect, column = args[0], args[1]
    left, top, size = _box_of(painted.polygons[0], expanded=expanded)
    assert size == pytest.approx(_expected_box(font), abs=0.01)
    assert size <= column + 0.01
    assert left >= rect.left() - 0.01
    assert left + size <= rect.left() + column + 0.01
    assert abs((left + size / 2) - (rect.left() + column / 2)) <= 1
    assert abs((top + size / 2) - (rect.top() + rect.height() / 2)) <= 1


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_default_font_keeps_a_10_px_arrow_and_a_20_px_indent(
    qtbot, monkeypatch, install_scheme, scheme: str
) -> None:
    install_scheme(scheme)
    pane = _pane(qtbot, None, selected=False, expanded=True)
    font = pane.list_view().font()
    assert changes_pane_module.arrow_box(font) == 10
    painted = _paint(pane, monkeypatch)
    _left, _top, size = _box_of(painted.polygons[0], expanded=True)
    assert size == pytest.approx(10, abs=0.01)
    group_left = painted.arrow_args[0][0][0].left()
    child_left = _child_glyph_left(pane, painted)
    assert child_left - group_left == 20


def _child_glyph_left(pane: ChangesPane, painted: _Painted) -> int:
    row = pane.model().row_at(_CHILD_ROW)
    assert isinstance(row, ChangeRow)
    glyph = changes_pane_module.CHANGE_GLYPHS[row.kind]
    # Only the group's children are indented, so theirs is the rightmost.
    return max(x for text, x in painted.glyph_columns if text == glyph)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_child_glyph_sits_right_of_the_arrow_at_40_px(
    qtbot, monkeypatch, install_scheme, scheme: str
) -> None:
    install_scheme(scheme)
    pane = _pane(qtbot, 40, selected=False, expanded=True)
    font = pane.list_view().font()
    painted = _paint(pane, monkeypatch)
    left, _top, size = _box_of(painted.polygons[0], expanded=True)
    child_left = _child_glyph_left(pane, painted)
    assert child_left > left + size
    group_left = painted.arrow_args[0][0][0].left()
    indent = max(20, changes_pane_module.glyph_width(font))
    assert child_left - group_left == indent


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("selected", [False, True])
@pytest.mark.parametrize("pixel_size", [None, 40])
def test_the_arrow_color_has_3_to_1_contrast_on_its_row(
    qtbot,
    monkeypatch,
    install_scheme,
    scheme: str,
    selected: bool,
    pixel_size: int | None,
) -> None:
    install_scheme(scheme)
    pane = _pane(qtbot, pixel_size, selected=selected, expanded=False)
    painted = _paint(pane, monkeypatch)
    color = painted.arrow_args[0][0][2]
    background = changes_pane_module.row_colors(
        pane.list_view().row_palette(), selected=selected
    ).background
    assert contrast_ratio(color, background) >= 3.0
