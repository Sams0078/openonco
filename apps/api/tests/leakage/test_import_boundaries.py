"""Static import-boundary checks (AST based)."""

import ast
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2] / "app"


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module)
    return found


def _violations(root: Path, forbidden_prefixes: tuple[str, ...]) -> list[str]:
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        for module in _imported_modules(path):
            if any(module == p or module.startswith(p + ".") for p in forbidden_prefixes):
                bad.append(f"{path.relative_to(APP_DIR.parent)} imports {module}")
    return bad


def test_app_never_imports_research() -> None:
    assert APP_DIR.is_dir()
    assert _violations(APP_DIR, ("research",)) == []


def test_inference_does_not_import_db_or_sqlalchemy() -> None:
    assert _violations(APP_DIR / "inference", ("app.db", "sqlalchemy")) == []


def test_engines_do_not_import_db_or_sqlalchemy_when_present() -> None:
    engines = APP_DIR / "engines"
    if engines.is_dir():
        assert _violations(engines, ("app.db", "sqlalchemy", "research")) == []


def test_onnx_vision_serving_never_imports_torch_or_research() -> None:
    onnx_targets = [
        APP_DIR / "engines" / "vision" / "bloodmnist_onnx.py",
        APP_DIR / "inference" / "vision_onnx.py",
        APP_DIR / "api" / "v1" / "imaging.py",
    ]
    for target in onnx_targets:
        assert target.is_file(), f"Missing expected module: {target}"
        imported = _imported_modules(target)
        forbidden = ("torch", "torchvision", "research")
        bad = [
            mod
            for mod in imported
            if any(mod == prefix or mod.startswith(prefix + ".") for prefix in forbidden)
        ]
        assert bad == [], f"{target.name} imported forbidden packages: {bad}"
