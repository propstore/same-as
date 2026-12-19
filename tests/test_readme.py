"""Every Python example in the README runs as written."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

README = Path(__file__).resolve().parent.parent / "README.md"
BLOCKS: list[str] = re.findall(r"```python\n(.*?)```", README.read_text(encoding="utf-8"), re.S)


def test_the_readme_has_python_examples() -> None:
    assert len(BLOCKS) >= 2, "the README has the assertion and the fusion examples"


@pytest.mark.parametrize("block", BLOCKS)
def test_each_readme_example_runs(block: str) -> None:
    exec(compile(block, str(README), "exec"), {})
