# coding: utf-8
"""校验仓库源码、脚本、测试和资源文件的命名规范。"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAKE_CASE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
SPECIAL_PYTHON_FILES = {"__init__.py", "__main__.py"}
TEST_FORBIDDEN_MARKERS = ("p0_", "p1_", "p2_", "p3_", "_features", "features_", "feature_")
EXCLUDED_DIRS = {
    ".git",
    ".github",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".import_linter_cache",
    "build",
    "dist",
    "release",
}
RESOURCE_EXTENSIONS = {".png", ".ico", ".wav", ".json"}


def _is_private_python(name: str) -> bool:
    stem = name.removesuffix(".py")
    return stem.startswith("_") and SNAKE_CASE.fullmatch(stem.removeprefix("_")) is not None


def _iter_files(directory: Path):
    for path in directory.rglob("*"):
        if not path.is_file():
            continue
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        yield path


def check_python_names() -> list[str]:
    violations = []
    for directory in (ROOT / "src", ROOT / "scripts", ROOT / "tests"):
        if not directory.exists():
            continue
        for path in _iter_files(directory):
            if path.suffix != ".py":
                continue
            if path.name in SPECIAL_PYTHON_FILES:
                continue
            stem = path.stem
            if not (SNAKE_CASE.fullmatch(stem) or _is_private_python(path.name)):
                violations.append(str(path.relative_to(ROOT)))
    return violations


def check_test_names() -> list[str]:
    violations = []
    tests_dir = ROOT / "tests"
    if not tests_dir.exists():
        return violations
    for path in tests_dir.glob("test_*.py"):
        if any(marker in path.stem for marker in TEST_FORBIDDEN_MARKERS):
            violations.append(str(path.relative_to(ROOT)))
    return violations


def check_directory_names() -> list[str]:
    violations = []
    for directory in (ROOT / "src", ROOT / "scripts", ROOT / "tests", ROOT / "assets"):
        if not directory.exists():
            continue
        for path in _iter_files(directory):
            relative = path.relative_to(directory)
            for part in relative.parts[:-1]:
                if part in {".git", "__pycache__"}:
                    continue
                if not SNAKE_CASE.fullmatch(part):
                    violations.append(str(path.relative_to(ROOT)))
                    break
    return violations


def check_resource_names() -> list[str]:
    violations = []
    assets_dir = ROOT / "assets"
    if not assets_dir.exists():
        return violations
    for path in assets_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in RESOURCE_EXTENSIONS:
            continue
        stem = path.stem
        if not SNAKE_CASE.fullmatch(stem):
            violations.append(str(path.relative_to(ROOT)))
    return violations


def main() -> int:
    groups = {
        "Python 文件": check_python_names(),
        "测试文件": check_test_names(),
        "目录": check_directory_names(),
        "静态资源": check_resource_names(),
    }
    violations = [item for items in groups.values() for item in items]
    if violations:
        print("文件命名检查失败：")
        for label, items in groups.items():
            if items:
                print(f"- {label}:")
                for item in sorted(set(items)):
                    print(f"  - {item}")
        return 1
    print("文件命名检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
