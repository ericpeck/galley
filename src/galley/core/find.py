"""Plain-text find for the find bar (#52) and its Keys only option (#62).

``find_starts`` returns where a query starts in a text. The query is always
literal: no regex, no whole word. Match case off folds case one character at
a time, so a match is always as long as the query.

``key_mask`` keeps the text of each object key and turns every other
character into a newline. The mask is as long as the text, so a match found
in it is at the same offset in the text. A query never holds a newline, so
no match can cross from one key into the next.

``replace_all`` replaces every match of a literal query in one pass, for
Find and Replace on Input. It finds what ``find_starts`` finds.

Offsets here count code points. ``utf16_offsets`` turns them into the UTF-16
positions a Qt document uses.

This module does not import Qt.
"""

import logging
import re
from bisect import bisect_left
from typing import Literal, NamedTuple

from ruamel.yaml.error import YAMLError
from ruamel.yaml.tokens import (
    AliasToken,
    AnchorToken,
    KeyToken,
    ScalarToken,
    TagToken,
)

from galley.core.format import _clib_available, _safe_yaml

FindSyntax = Literal["JSON", "YAML"]

_LOG = logging.getLogger(__name__)

# A JSON key: a string on one line, then a colon. Group 1 is the text between
# the quotes. Valid JSON never puts a colon after a value, and a scan that
# starts inside a string ends at that string's closing quote, so only keys
# match.
_JSON_KEY = re.compile(r'"([^"\\\n]*(?:\\.[^"\\\n]*)*)"[ \t]*:')
_ASTRAL = re.compile("[\U00010000-\U0010ffff]")
_QUOTED_STYLES = frozenset({"'", '"'})
_BLOCK_STYLES = frozenset({"|", ">"})
_LINE_BREAK = re.compile("\r\n|[\r\n\x85\u2028\u2029]")
_INDENT = " \t"
# The pure scanner reads about 1.8 million characters a second and this runs
# on the UI thread, so past this size the keys the C scanner found before it
# stopped are kept. It matches the YAML busy size, YAML_BUSY_BYTES in
# galley.app.limits, which galley.core may not import.
_PURE_RESCAN_MAX_CHARS = 192_000
_TRAILING = " \t\r\n\x85\u2028\u2029"
_GAP = "\n"
_BOM = "\ufeff"


def find_starts(text: str, query: str, *, match_case: bool) -> list[int]:
    """Where ``query`` starts in ``text``, left to right, without overlaps.

    An empty query, or one with a newline, finds nothing.
    """
    if not query or _GAP in query:
        return []
    flags = 0 if match_case else re.IGNORECASE
    pattern = re.compile(re.escape(query), flags)
    return [match.start() for match in pattern.finditer(text)]


class Replaced(NamedTuple):
    """The text after a replace, and where each replacement is in it.

    ``spans`` are UTF-16 ``(start, end)`` offsets in ``text``, in order.
    """

    text: str
    spans: list[tuple[int, int]]


def replace_all(
    text: str, query: str, replacement: str, *, match_case: bool
) -> Replaced:
    """Replace each match of ``query`` with ``replacement``, as typed.

    Matches are :func:`find_starts`: literal, left to right, without
    overlaps. Match case off finds any case but inserts ``replacement``
    unchanged. The new text is built in one join.
    """
    starts = find_starts(text, query, match_case=match_case)
    if not starts:
        return Replaced(text, [])
    length = len(query)
    pieces: list[str] = []
    last = 0
    for start in starts:
        pieces.append(text[last:start])
        pieces.append(replacement)
        last = start + length
    pieces.append(text[last:])
    new_text = "".join(pieces)
    grow = len(replacement) - length
    new_starts = [start + index * grow for index, start in enumerate(starts)]
    new_ends = [start + len(replacement) for start in new_starts]
    astral = astral_offsets(new_text)
    return Replaced(
        new_text,
        list(
            zip(
                utf16_offsets(new_starts, astral),
                utf16_offsets(new_ends, astral),
                strict=True,
            )
        ),
    )


def key_spans(text: str, syntax: FindSyntax) -> list[tuple[int, int]]:
    """``(start, end)`` of each object key's text, in order.

    Quotes are not part of a key. The scan never raises: text that stops
    parsing keeps the keys found before that point.
    """
    if syntax == "YAML":
        return _yaml_keys(text)
    return [match.span(1) for match in _JSON_KEY.finditer(text)]


def key_mask(text: str, syntax: FindSyntax) -> str:
    """``text`` with every character outside a key turned into a newline."""
    parts: list[str] = []
    last = 0
    for start, end in key_spans(text, syntax):
        parts.append(_GAP * (start - last))
        parts.append(text[start:end])
        last = end
    parts.append(_GAP * (len(text) - last))
    return "".join(parts)


def astral_offsets(text: str) -> list[int]:
    """Offsets of the characters outside the Basic Multilingual Plane.

    Each one is two UTF-16 code units, so it moves every later offset.
    """
    if text.isascii():
        return []
    return [match.start() for match in _ASTRAL.finditer(text)]


def utf16_offsets(offsets: list[int], astral: list[int]) -> list[int]:
    """``offsets`` in code points, as UTF-16 positions.

    ``astral`` is :func:`astral_offsets` of the same text.
    """
    if not astral:
        return offsets
    return [offset + bisect_left(astral, offset) for offset in offsets]


def _yaml_keys(text: str, *, pure: bool = False) -> list[tuple[int, int]]:
    """Key spans from the YAML scanner's tokens.

    A key is the scalar or alias after a ``KeyToken``, past any anchor or
    tag. An alias key's span is the alias, ``*`` included. A ``|`` or ``>``
    key's span is its text lines: the indicator line and the indentation
    before the first text are left out.

    Both scanners count characters, but over a leading BOM the C scanner
    starts at 0 and the pure one at 1. The BOM is cut off first so both see
    the same text, and the spans move back by one. ``pure`` forces the Python
    scanner. Otherwise, when the C scanner rejects the text, the pure one
    scans it again, as Format does. That rescan runs only for text up to
    ``_PURE_RESCAN_MAX_CHARS`` characters. A larger text keeps the keys the C
    scanner found before it stopped. Text the C scanner reads is scanned once.
    """
    shift = 1 if text.startswith(_BOM) else 0
    source = text[shift:]
    spans, failed = _scan_keys(source, shift, pure=pure)
    if (
        failed
        and not pure
        and len(source) <= _PURE_RESCAN_MAX_CHARS
        and _clib_available()
    ):
        spans, stopped = _scan_keys(source, shift, pure=True)
    else:
        stopped = failed
    if stopped:
        _LOG.debug("YAML scan stopped; Keys only uses the keys found so far.")
    return spans


def _scan_keys(
    source: str, shift: int, *, pure: bool
) -> tuple[list[tuple[int, int]], bool]:
    """The key spans before the scan ends, and whether a YAML error ended it."""
    spans: list[tuple[int, int]] = []
    after_key = False
    try:
        for token in _safe_yaml(pure=pure).scan(source):
            if isinstance(token, KeyToken):
                after_key = True
                continue
            if after_key and isinstance(token, (AnchorToken, TagToken)):
                continue
            if after_key and isinstance(token, (ScalarToken, AliasToken)):
                start = token.start_mark.index
                end = token.end_mark.index
                if isinstance(token, ScalarToken):
                    if token.style in _QUOTED_STYLES:
                        start += 1
                        end -= 1
                    elif token.style in _BLOCK_STYLES:
                        start, end = _block_text(source, start, end)
                spans.append((start + shift, end + shift))
            after_key = False
    except YAMLError:
        return spans, True
    return spans, False


def _block_text(source: str, start: int, end: int) -> tuple[int, int]:
    """The text of a block scalar token, without its indicator line.

    ``start`` is the ``|`` or ``>``. The span starts at the first character
    after the indentation of the line below, and drops the line breaks and
    spaces at its end.
    """
    header_end = _LINE_BREAK.search(source, start, end)
    if header_end is None:
        return end, end
    first = header_end.end()
    while first < end and source[first] in _INDENT:
        first += 1
    last = end
    while last > first and source[last - 1] in _TRAILING:
        last -= 1
    return first, last
