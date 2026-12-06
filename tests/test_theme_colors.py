"""Enforce the AGENTS.md color boundary: raw colors live only in theme.py.

Widgets outside ``galley/app/theme.py`` must use ``QPalette`` roles or
palette-aware helpers from ``theme.py`` rather than hard-coded hex/rgb
literals or raw light-mode constants from ``theme.py``. The only allowed
raw constant imports outside ``theme.py`` are ``ACCENT`` (for the Format
button fill and brand accent icon) and syntax-highlighting constants in
``highlighter.py``.
"""

import ast
import re
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[1] / "src" / "galley" / "app"

_HEX_6_OR_8 = re.compile(r"(?<![&\w])#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})(?![0-9a-fA-F])")
_CSS_HEX_3 = re.compile(
    r"(?:color|background|border)[^;\n]*#[0-9a-fA-F]{3}(?![0-9a-fA-F])",
    re.IGNORECASE,
)
_EXACT_HEX_3 = re.compile(r"^#[0-9a-fA-F]{3}$")
_LITERAL_RGB = re.compile(r"\brgba?\s*\(\s*\d", re.IGNORECASE)
_CONSTANT_NAME = re.compile(r"^[A-Z][A-Z0-9_]+$")

_ALLOWED_THEME_CONSTANTS: dict[str, frozenset[str]] = {
    "highlighter.py": frozenset(
        {
            "ACCENT_INK",
            "ACCENT_INK_DARK",
            "STRING",
            "STRING_DARK",
            "TEXT_CODE_VALUE",
            "TEXT_CODE_VALUE_DARK",
            "TEXT_MUTED",
            "TEXT_MUTED_DARK",
        }
    ),
    "icons.py": frozenset({"ACCENT"}),
    "style.py": frozenset({"ACCENT"}),
}


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        if (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            ids.add(id(node.body[0].value))
    return ids


def _theme_module_aliases(tree: ast.AST) -> set[str]:
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "galley.app.theme" and alias.asname:
                    aliases.add(alias.asname)
        elif isinstance(node, ast.ImportFrom) and node.module == "galley.app":
            for alias in node.names:
                if alias.name == "theme":
                    aliases.add(alias.asname or alias.name)
    return aliases


def find_color_boundary_violations(app_dir: Path) -> list[str]:
    """Return every color-boundary violation outside ``theme.py``."""
    violations: list[str] = []
    for path in sorted(app_dir.glob("*.py")):
        if path.name == "theme.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        docstrings = _docstring_nodes(tree)
        allowed_consts = _ALLOWED_THEME_CONSTANTS.get(path.name, frozenset())
        theme_aliases = _theme_module_aliases(tree)

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "galley.app.theme":
                for alias in node.names:
                    if (
                        _CONSTANT_NAME.match(alias.name)
                        and alias.name not in allowed_consts
                    ):
                        violations.append(
                            f"{path.name}:{node.lineno} imports raw theme constant "
                            f"{alias.name!r}"
                        )
            elif (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in theme_aliases
                and _CONSTANT_NAME.match(node.attr)
                and node.attr not in allowed_consts
            ):
                violations.append(
                    f"{path.name}:{node.lineno} reads raw theme constant {node.attr!r}"
                )
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "QColor"
            ):
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(
                        arg.value, (str, int)
                    ):
                        violations.append(
                            f"{path.name}:{node.lineno} calls QColor with literal "
                            f"{arg.value!r}"
                        )
                        break
            elif (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in docstrings
            ):
                text = node.value
                if (
                    _HEX_6_OR_8.search(text)
                    or _CSS_HEX_3.search(text)
                    or _EXACT_HEX_3.match(text.strip())
                ):
                    violations.append(
                        f"{path.name}:{node.lineno} contains hard-coded hex color "
                        f"literal"
                    )
                elif _LITERAL_RGB.search(text):
                    violations.append(
                        f"{path.name}:{node.lineno} contains hard-coded rgb/rgba "
                        f"literal"
                    )
    return violations


def test_app_keeps_raw_colors_inside_theme() -> None:
    violations = find_color_boundary_violations(_APP_DIR)
    assert violations == [], (
        "Hard-coded colors belong in galley/app/theme.py (AGENTS.md). "
        "Use QPalette roles or palette-aware helpers from theme.py instead: "
        + "; ".join(violations)
    )


def test_scanner_catches_hex_rgb_qcolor_and_theme_constants(tmp_path: Path) -> None:
    (tmp_path / "widget.py").write_text(
        '"""Issue (#148) docstring is ignored."""\n'
        "from galley.app import theme\n"
        "from galley.app.theme import ERROR\n"
        "A = '#AA0B56'\n"
        "B = 'color: #333;'\n"
        "C = 'background: rgba(10, 20, 30, 0.5);'\n"
        "D = QColor(255, 0, 0)\n"
        "E = theme.WINDOW_BG\n",
        encoding="utf-8",
    )
    violations = find_color_boundary_violations(tmp_path)
    assert len(violations) == 6
    assert any("ERROR" in item for item in violations)
    assert any("WINDOW_BG" in item for item in violations)
    assert any("hex color" in item for item in violations)
    assert any("rgb/rgba" in item for item in violations)
    assert any("QColor with literal" in item for item in violations)


def test_scanner_allows_palette_interpolation_and_issue_numbers(
    tmp_path: Path,
) -> None:
    (tmp_path / "widget.py").write_text(
        '"""Palette-based stylesheet (#148)."""\n'
        "from galley.app.theme import error_color\n"
        "def style(c):\n"
        '    return f"color: rgb({c.red()}, {c.green()}, {c.blue()});"\n',
        encoding="utf-8",
    )
    assert find_color_boundary_violations(tmp_path) == []
