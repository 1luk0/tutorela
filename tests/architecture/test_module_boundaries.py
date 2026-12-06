"""Verifica las fronteras del monolito modular (Principio I de la constitución).

1. Ningún módulo importa `models` ni `repositories` de otro módulo (solo services, schemas o
   interfaces/puertos).
2. `app.core` y `app.shared` no importan módulos de dominio (salvo el contenedor de composición).
3. Contratos de import-linter (capas acíclicas) en pyproject.toml.
"""

import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULES_DIR = ROOT / "app" / "modules"
FORBIDDEN_FOREIGN = {"models", "repositories"}


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
            names.extend(f"{node.module}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            names.extend(a.name for a in node.names)
    return names


def _module_files() -> list[tuple[str, Path]]:
    result = []
    for module_dir in sorted(p for p in MODULES_DIR.iterdir() if p.is_dir()):
        if module_dir.name.startswith("__"):
            continue
        for file in module_dir.rglob("*.py"):
            result.append((module_dir.name, file))
    return result


def test_no_module_imports_foreign_models_or_repositories() -> None:
    violations = []
    for owner, file in _module_files():
        for name in _imports(file):
            parts = name.split(".")
            if len(parts) >= 4 and parts[:2] == ["app", "modules"]:
                target, layer = parts[2], parts[3]
                if target != owner and layer in FORBIDDEN_FOREIGN:
                    violations.append(f"{file.relative_to(ROOT)} -> {name}")
    assert not violations, "Imports prohibidos entre módulos:\n" + "\n".join(violations)


def test_core_and_shared_do_not_import_domain_modules() -> None:
    violations = []
    for base in ("core", "shared"):
        for file in (ROOT / "app" / base).rglob("*.py"):
            if file.name in {"container.py", "model_registry.py"}:
                continue
            for name in _imports(file):
                if name.startswith("app.modules") or name.startswith("app.jobs"):
                    violations.append(f"{file.relative_to(ROOT)} -> {name}")
    assert not violations, "core/shared no deben depender de módulos:\n" + "\n".join(violations)


@pytest.mark.skipif(shutil.which("lint-imports") is None and not (
    Path(sys.executable).parent / "lint-imports.exe").exists(), reason="import-linter no instalado")
def test_import_linter_contracts() -> None:
    exe = shutil.which("lint-imports") or str(Path(sys.executable).parent / "lint-imports.exe")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    result = subprocess.run([exe], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", env=env)
    assert result.returncode == 0, result.stdout + result.stderr
