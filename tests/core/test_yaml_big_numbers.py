"""A YAML number past Python's digit limit is refused with a typed error (#235).

Python won't turn an int with more than ``sys.get_int_max_str_digits()``
digits into decimal text, so Galley can't write one. Format, Format to JSON,
Validate and Compare's loader all raise the same located ``InputError``
instead of Python's own sentence. Each test runs once per YAML engine. The
numbers are built in code, in the four forms YAML writes them.
"""

import sys

import pytest
from tests.core import test_yaml_engine_parity as parity

from galley.core.diff import load_document as load_for_compare
from galley.core.errors import InputError
from galley.core.format import (
    format_document,
    format_yaml,
    load_document,
    validate_document,
    yaml_json_value,
)

engine = parity.engine
pytestmark = pytest.mark.usefixtures("engine")

_KIND = "number_too_long"
_LIMIT = sys.get_int_max_str_digits()

# (name, too long to write, just short enough to write). The limit is 4300
# decimal digits: 2**14284 is under it and 2**14285 is over.
_NUMBERS = (
    ("decimal", "9" * (_LIMIT + 1), "9" * _LIMIT),
    ("hex", "0x" + "f" * 3700, "0x" + "f" * 3500),
    ("octal", "0o" + "7" * 4800, "0o" + "7" * 4000),
    ("binary", "0b" + "1" * 14300, "0b" + "1" * 14000),
    ("negative hex", "-0x" + "f" * 3700, "-0x" + "f" * 3500),
    ("hex with underscores", "0x" + "ff_" * 1900 + "ff", "0x" + "ff_" * 1700 + "ff"),
)
_TOO_LONG = [pytest.param(long, id=name) for name, long, _short in _NUMBERS]
_WRITABLE = [pytest.param(short, id=name) for name, _long, short in _NUMBERS]


def _document(number: str) -> str:
    return f"a: 1\nb:\n  - {number}\n"


def _raised(call) -> InputError:
    with pytest.raises(InputError) as caught:
        call()
    return caught.value


def test_the_limit_is_the_interpreters_not_galleys() -> None:
    assert _LIMIT == 4300


@pytest.mark.parametrize("number", _TOO_LONG)
def test_format_refuses_the_number_with_its_line(number: str) -> None:
    error = _raised(lambda: format_document(_document(number), "yaml", "yaml"))
    assert error.kind == _KIND
    assert (error.lineno, error.colno) == (3, 5)
    assert error.details == {"limit": _LIMIT}


@pytest.mark.parametrize("number", _TOO_LONG)
def test_every_yaml_entry_point_raises_the_same_error(number: str) -> None:
    text = _document(number)
    expected = _raised(lambda: format_document(text, "yaml", "yaml"))
    calls = (
        lambda: format_yaml(text),
        lambda: format_yaml(text, sort_keys=True),
        lambda: format_document(text, "yaml", "json"),
        lambda: yaml_json_value(text),
        lambda: validate_document(text, "yaml"),
        lambda: load_document(text, "yaml"),
        lambda: load_for_compare(text, "yaml"),
        lambda: load_for_compare(text.encode(), "yaml"),
    )
    for call in calls:
        error = _raised(call)
        assert (error.kind, error.lineno, error.colno, error.details) == (
            expected.kind,
            expected.lineno,
            expected.colno,
            expected.details,
        )


@pytest.mark.parametrize("number", _TOO_LONG)
def test_a_number_as_a_whole_document_or_a_complex_key(number: str) -> None:
    for text, line in (
        (number + "\n", 1),
        (f"? {number}\n: 1\n", 1),
        (f"x:\n  ? {number}\n  : 1\n", 2),
    ):
        for call in (
            lambda text=text: format_document(text, "yaml", "yaml"),
            lambda text=text: validate_document(text, "yaml"),
        ):
            error = _raised(call)
            assert (error.kind, error.lineno) == (_KIND, line)


@pytest.mark.parametrize("number", _TOO_LONG)
def test_a_number_in_a_flow_collection_and_an_alias_anchor(number: str) -> None:
    for text in (f"a: [1, {number}]\n", f"a: &n {number}\nb: *n\n"):
        assert _raised(lambda text=text: validate_document(text, "yaml")).kind == _KIND
        error = _raised(lambda text=text: format_document(text, "yaml", "json"))
        assert error.kind == _KIND


def test_an_explicitly_tagged_number_is_refused() -> None:
    text = "a: !!int " + "9" * (_LIMIT + 1) + "\n"
    assert _raised(lambda: validate_document(text, "yaml")).kind == _KIND


@pytest.mark.parametrize("number", _WRITABLE)
def test_a_number_within_the_limit_still_formats(number: str) -> None:
    text = _document(number)
    validate_document(text, "yaml")
    assert format_document(text, "yaml", "yaml")
    assert format_document(text, "yaml", "json")
    assert load_for_compare(text, "yaml") is not None


def test_a_long_string_of_digits_is_not_a_number() -> None:
    text = f"a: '{'9' * 5000}'\nb: !!str {'9' * 5000}\n"
    validate_document(text, "yaml")
    assert "9" * 5000 in format_document(text, "yaml", "yaml")


def test_a_float_with_many_digits_is_not_refused() -> None:
    validate_document(f"a: {'9' * 5000}.5\n", "yaml")


def test_a_number_past_the_depth_path_is_refused_the_same() -> None:
    levels = 300
    lines = [f"{'  ' * level}a:" for level in range(levels)]
    lines.append(f"{'  ' * levels}n: 0x{'f' * 3700}")
    text = "\n".join(lines) + "\n"
    for call in (
        lambda: format_document(text, "yaml", "yaml"),
        lambda: validate_document(text, "yaml"),
        lambda: format_document(text, "yaml", "json"),
        lambda: load_for_compare(text, "yaml"),
    ):
        error = _raised(call)
        assert (error.kind, error.lineno) == (_KIND, levels + 1)
