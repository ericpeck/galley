"""A YAML key Python can't hold, at any depth (#236).

A sequence key such as ``? [a, b]`` loads as a tuple, so YAML formats and
Format to JSON raises ``NotJSONKeyError``. Past 256 levels the explicit-stack
loader must do the same, not raise a raw ``TypeError``. A key Python can't
hash at all raises ruamel's "found unhashable key" error, shallow or deep.
Each test runs once per YAML engine.
"""

import pytest
from ruamel.yaml.constructor import ConstructorError
from tests.core import test_yaml_engine_parity as parity

from galley.core.diff import load_document as load_for_compare
from galley.core.errors import InputError
from galley.core.format import (
    NotJSONKeyError,
    format_document,
    load_document,
    validate_document,
    yaml_json_value,
)

engine = parity.engine
pytestmark = pytest.mark.usefixtures("engine")

# Levels of nesting around the key: shallow, and past the 256 that ruamel's
# own loader takes, under the 512 Galley allows.
_LEVELS = (0, 3, 255, 300, 400)


def _nested(levels: int, entry: list[str]) -> str:
    lines = [f"{'  ' * level}a:" for level in range(levels)]
    lines.extend("  " * levels + line for line in entry)
    return "\n".join(lines) + "\n"


_LIST_KEYS = (
    ["? [a, b]", ": 1"],
    ["? - a", "  - b", ": 1"],
    ["? [a, 2, null]", ": 1", "z: 2"],
    ["? &k [a, b]", ": 1", "z: *k"],
)
_UNHASHABLE_KEYS = (
    ["? {a: b}", ": 1"],
    ["? [[a]]", ": 1"],
    ["? [a, {b: c}]", ": 1"],
    ["? - a", "  - - b", ": 1"],
)


@pytest.mark.parametrize("levels", _LEVELS)
@pytest.mark.parametrize("entry", _LIST_KEYS)
def test_a_list_key_formats_as_yaml_at_any_depth(
    levels: int,
    entry: list[str],
) -> None:
    text = _nested(levels, entry)
    validate_document(text, "yaml")
    assert format_document(text, "yaml", "yaml")
    assert isinstance(
        next(iter(_innermost(load_document(text, "yaml"), levels))), tuple
    )


def _innermost(value: object, levels: int) -> dict:
    for _ in range(levels):
        assert isinstance(value, dict)
        value = value["a"]
    assert isinstance(value, dict)
    return value


@pytest.mark.parametrize("levels", _LEVELS)
@pytest.mark.parametrize("entry", _LIST_KEYS)
def test_a_list_key_is_the_typed_json_error_at_any_depth(
    levels: int,
    entry: list[str],
) -> None:
    text = _nested(levels, entry)
    for call in (
        lambda: format_document(text, "yaml", "json"),
        lambda: yaml_json_value(text),
    ):
        with pytest.raises(NotJSONKeyError, match="not_json_key"):
            call()


@pytest.mark.parametrize("levels", _LEVELS)
@pytest.mark.parametrize("entry", _UNHASHABLE_KEYS)
def test_a_key_python_cannot_hash_is_ruamels_error_at_any_depth(
    levels: int,
    entry: list[str],
) -> None:
    text = _nested(levels, entry)
    for call in (
        lambda: format_document(text, "yaml", "yaml"),
        lambda: format_document(text, "yaml", "json"),
        lambda: validate_document(text, "yaml"),
    ):
        with pytest.raises(ConstructorError, match="found unhashable key"):
            call()


@pytest.mark.parametrize("levels", (3, 300))
def test_compare_loads_a_list_key_at_any_depth(levels: int) -> None:
    text = _nested(levels, ["? [a, b]", ": 1"])
    assert load_for_compare(text, "yaml") is not None


def test_too_deep_still_wins_past_the_limit() -> None:
    text = _nested(600, ["? [a, b]", ": 1"])
    with pytest.raises(InputError) as caught:
        format_document(text, "yaml", "yaml")
    assert caught.value.kind == "too_deep"
