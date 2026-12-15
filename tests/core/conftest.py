"""Shared fixtures for galley.core tests."""

import pytest
import ruamel.yaml.main as ruamel_main

import galley.core.format as format_module


@pytest.fixture(params=("c", "pure"))
def engine(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    """Run a test once with ruamel's C engine and once with pure Python."""
    if request.param == "c":
        if not format_module._clib_available():
            pytest.skip("ruamel.yaml.clib is not installed")
        return "c"
    monkeypatch.setattr(ruamel_main, "CParser", None)
    monkeypatch.setattr(ruamel_main, "CEmitter", None)
    monkeypatch.setattr(format_module, "_CLIB_READY", False)
    return "pure"
