"""Plain-language sentences for syntax problems.

Core reports a code, a line, and a column. The words live here. A
sentence names the line only; a pane row shows the column beside it.
"""

import json
import re
from typing import assert_never

from galley.app.banner import banner_text
from galley.core.errors import InputError
from galley.core.problems import (
    HTMLProblemCode,
    Problem,
    ProblemCode,
    XMLProblemCode,
    is_html_code,
    is_xml_code,
)

# Longer keys are cut to this many characters and end with "…".
KEY_DISPLAY_LIMIT = 40

# After the scan guessed at a repair, a later problem may come from the guess.
UNCERTAIN_SUFFIX = "(may be caused by an earlier error)"
STOPPED_TEXT = "Galley stopped checking after this point."
_JSON_LITERALS = {"True": "true", "False": "false", "None": "null"}


def message_for(problem: Problem) -> str:
    """Return the sentence for ``problem``."""
    line = problem.lineno
    code: ProblemCode = problem.code
    if code == "missing_comma":
        return f"Missing comma at the end of line {line}."
    if code == "unclosed_quote":
        return f"Unclosed quote on line {line}."
    if code == "trailing_comma":
        return f"Trailing comma at the end of line {line}."
    if code == "unexpected_close":
        token = problem.token if problem.token else "}"
        return f"Unexpected {token} on line {line}."
    if code == "unquoted_key":
        return f"Put double quotes around the key on line {line}."
    if code == "single_quotes":
        return f"Use double quotes instead of single quotes on line {line}."
    if code == "python_literal":
        # Python's True, False and None are JSON's true, false and null (#195).
        written = _JSON_LITERALS.get(problem.token, "null")
        return f"Use {written} instead of {problem.token or 'None'} on line {line}."
    if code == "python_tuple":
        return f"Use [ and ] instead of ( and ) for a list on line {line}."
    if code == "json_comment":
        return f"JSON doesn't allow comments. Remove the comment on line {line}."
    if code == "missing_close":
        opener = problem.token if problem.token else "{"
        closer = {"[": "]", "(": ")"}.get(opener, "}")
        return f"Missing {closer} for the {opener} opened on line {line}."
    if code == "incomplete":
        return f"The text ends on line {line} before the JSON document finishes."
    if code in ("json_duplicate", "yaml_duplicate"):
        return _duplicate_key_text(problem.token, line)
    if code == "json_other":
        return f"Couldn't read this JSON on line {line}."
    if code == "json_stopped":
        return STOPPED_TEXT
    if code == "yaml_tab":
        return f"Line {line} starts with a tab. YAML needs spaces for indenting."
    if code == "yaml_incomplete":
        return f"The text ends on line {line} before the YAML document finishes."
    if code == "yaml_colon":
        return f"Missing colon after the key on line {line}."
    if code == "yaml_other":
        return f"Couldn't read this YAML on line {line}."
    if is_xml_code(code):
        return _xml_text(problem, code)
    if is_html_code(code):
        return _html_text(problem, code)
    assert_never(code)


def _xml_text(problem: Problem, code: XMLProblemCode) -> str:
    """The sentence for an XML problem (#63, Bill's B4 wording).

    Each code has its own branch. A code missing here is a type error, and
    an unknown one raises.
    """
    line = problem.lineno
    name = _markup_name(problem.token)
    if code == "xml_mismatched_tag":
        closing = _markup_name(problem.found)
        return f"Line {line} closes </{closing}>, but <{name}> is still open."
    if code == "xml_unclosed":
        return f"<{name}> opened on line {line} is never closed."
    if code == "xml_unfinished_tag":
        return f"The tag on line {line} isn't finished."
    if code == "xml_unfinished_comment":
        return f"The comment on line {line} isn't finished."
    if code == "xml_unfinished_pi":
        return f"The processing instruction on line {line} isn't finished."
    if code == "xml_unclosed_cdata":
        return f"The CDATA section on line {line} isn't finished."
    if code == "xml_bad_token":
        return (
            f"Unexpected character on line {line}. "
            "Write < as &lt; and & as &amp; in text."
        )
    if code == "xml_duplicate_attribute":
        return f"Attribute {name} appears twice in this tag."
    if code == "xml_undefined_entity":
        return f"Unknown entity &{name}; on line {line}."
    if code == "xml_entity_declared":
        return f"Galley doesn't load DTD entities. Remove the <!ENTITY> on line {line}."
    if code == "xml_unbound_prefix":
        return f"Prefix {name} isn't declared. Add an xmlns:{name} attribute."
    if code == "xml_after_root":
        return (
            f"Text after the root element on line {line}. XML allows one root element."
        )
    if code == "xml_no_root":
        return "There's no root element."
    if code == "xml_other":
        return f"Couldn't read this XML on line {line}."
    assert_never(code)


def _html_text(problem: Problem, code: HTMLProblemCode) -> str:
    """The sentence for an HTML structure problem (#63, Bill's slice 5 wording).

    The tag name is shown as written. Each code has its own branch, and an
    unknown one raises.
    """
    line = problem.lineno
    name = _markup_name(problem.token)
    if code == "html_unexpected_close":
        return f"Line {line} closes </{name}>, but nothing open matches it."
    if code == "html_unclosed":
        return f"<{name}> opened on line {line} is never closed."
    assert_never(code)


def _markup_name(name: str) -> str:
    """An XML or HTML name, such as a tag or an entity, cut like a long key."""
    if len(name) > KEY_DISPLAY_LIMIT:
        return name[:KEY_DISPLAY_LIMIT] + "…"
    return name


def _duplicate_key_text(key: str, line: int) -> str:
    if not key:
        return f"Remove the repeated key on line {line}."
    return f"Remove the repeated key {quoted_key(key)} on line {line}."


def quoted_key(key: str) -> str:
    """Return ``key`` in double quotes, escaped the way JSON writes it.

    Characters that do not print, such as a zero-width space or a
    direction mark, are shown as ``\\uXXXX`` so the key reads as typed.
    """
    if len(key) > KEY_DISPLAY_LIMIT:
        key = key[:KEY_DISPLAY_LIMIT] + "…"
    quoted = json.dumps(key, ensure_ascii=False)
    return "".join(
        char if char.isprintable() else f"\\u{ord(char):04x}" for char in quoted
    )


def row_accessible_name(message: str, lineno: int | None) -> str:
    """A row's screen-reader name: ``Line N: message``, said once (Bill, #229).

    The message alone when it already names line ``lineno``, or when the
    error has no line, so the line is never said twice or made up.
    """
    if lineno is None or _names_line(message, lineno):
        return message
    return f"Line {lineno}: {message}"


def _names_line(message: str, lineno: int) -> bool:
    return re.search(rf"\b[Ll]ine {lineno}\b", message) is not None


def accessible_text(problem: Problem) -> str:
    """Return the screen-reader text for one problem row."""
    if problem.code == "yaml_tab":
        message = "Starts with a tab. YAML needs spaces for indenting."
        return row_accessible_name(message, problem.lineno)
    message = message_for(problem)
    if problem.uncertain:
        message = f"{message} {UNCERTAIN_SUFFIX}"
    return row_accessible_name(message, problem.lineno)


def problem_count_text(count: int) -> str:
    """Return the status-bar count. Zero is not a status."""
    noun = "problem" if count == 1 else "problems"
    return f"{count} {noun}"


def place_text(lineno: int, colno: int) -> str:
    """``Line N, Col M``, or ``Line N`` when the column is not known."""
    if colno > 0:
        return f"Line {lineno}, Col {colno}"
    return f"Line {lineno}"


def shown_count_text(shown: int, total: int) -> str:
    """The note under a cut list: ``Showing the first 100 of 240 problems.``"""
    return f"Showing the first {shown} of {total} problems."


def announcement_text(count: int, first: "DisplayProblem") -> str:
    """What a screen reader hears after a check that found problems."""
    message = first.message.rstrip(".")
    return f"{problem_count_text(count)}. First: {message}, line {first.lineno}"


class DisplayProblem:
    """One row in the Problems pane.

    ``colno`` is 0 when the column is not known. An ``uncertain`` row may
    come from an earlier problem and shows ``UNCERTAIN_SUFFIX``. A
    ``json_stopped`` row is a note that ends the list, not a problem.
    """

    def __init__(
        self,
        lineno: int,
        message: str,
        accessible: str,
        code: str,
        colno: int = 0,
        uncertain: bool = False,
    ) -> None:
        self.lineno = lineno
        self.message = message
        self.accessible = accessible
        self.code = code
        self.colno = colno
        self.uncertain = uncertain

    def is_note(self) -> bool:
        return self.code == "json_stopped"

    def full_message(self) -> str:
        """The message with the uncertain suffix, as the row shows it."""
        if self.uncertain:
            return f"{self.message} {UNCERTAIN_SUFFIX}"
        return self.message


def display_problem(problem: Problem) -> DisplayProblem:
    """Build a pane row from a core problem."""
    return DisplayProblem(
        problem.lineno,
        message_for(problem),
        accessible_text(problem),
        problem.code,
        problem.colno,
        problem.uncertain,
    )


def display_input_error(error: InputError) -> DisplayProblem:
    """Build a pane row from a located input error.

    The row's sentence names the line at most, never the column, which the
    place line shows (#227). The banners keep their own sentences.
    """
    message = input_error_row_text(error)
    line = error.lineno if error.lineno is not None else 1
    column = error.colno if error.colno is not None else 0
    accessible = row_accessible_name(message, error.lineno)
    return DisplayProblem(line, message, accessible, error.kind, column)


def input_error_row_text(error: InputError) -> str:
    """The Problems row sentence for an input error (Bill, #227).

    Invalid UTF-8 with a line and a bad escape drop the banner's column.
    An offset-only invalid UTF-8 error and too_deep keep the banner's
    sentence, which names no column.
    """
    if error.kind == "invalid_utf8" and error.lineno is not None:
        return (
            "This file isn't valid UTF-8, so Galley can't read it. "
            f"The first bad byte is on line {error.lineno}. "
            "Save the file as UTF-8 and open it again."
        )
    if error.kind == "bad_escape":
        escape = error.details["escape"]
        return (
            f"Line {error.lineno} has an invalid character escape ({escape}) "
            "that can't be saved as UTF-8."
        )
    return banner_text(error)
