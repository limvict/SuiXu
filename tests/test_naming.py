# coding: utf-8
"""测试文件命名守门。"""

from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def tests_dir() -> Path:
    return Path(__file__).resolve().parent


def test_test_files_follow_module_or_integration_naming(tests_dir):
    forbidden_stems = ("p0_", "p1_", "p2_", "p3_", "_features", "features_", "feature_")
    violations = []
    for path in tests_dir.glob("test_*.py"):
        stem = path.stem
        if any(marker in stem for marker in forbidden_stems):
            violations.append(path.name)

    assert not violations, f"测试文件使用了已废弃的命名：{sorted(violations)}"


def test_test_files_use_snake_case(tests_dir):
    import re

    violations = [
        path.name
        for path in tests_dir.glob("*.py")
        if path.name not in {"__init__.py"}
        and re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*\.py", path.name) is None
    ]
    assert not violations, f"测试文件未使用 snake_case：{sorted(violations)}"
