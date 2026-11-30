"""The code blocks of the RAICHU translator's pages run as written.

Policy, the one these pages were written under:

- the ``python`` fenced blocks of a page are executed in order in one shared
  namespace, so a later block builds on an earlier one. A block preceded by
  an ``<!-- skip -->`` comment is illustrative and is not executed;
- a page runs in a fresh temporary directory, so an example that writes a
  file leaves nothing in the checkout.
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

import pytest

pytest.importorskip("pyraichu")

PAGES = sorted((Path(__file__).resolve().parents[2] / "docs/manual/raichu").glob("*.md"))

# A fence closes at the indentation it opened with: a block nested in an
# admonition is indented, and a closing fence matched without its indentation
# would swallow everything up to the next block.
_FENCE = re.compile(
    r"(?P<skip><!--\s*skip\s*-->\n)?(?P<indent>[ \t]*)```python\b[^\n]*\n(?P<body>.*?)\n(?P=indent)```",
    re.DOTALL,
)


def test_the_pages_are_found():
    assert {page.name for page in PAGES} >= {"authoring.md", "running.md"}


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_the_python_blocks_of_a_page_run(page: Path, tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    namespace: dict = {"__name__": "__doc_example__"}
    for number, match in enumerate(_FENCE.finditer(page.read_text()), start=1):
        if match.group("skip"):
            continue
        source = textwrap.dedent(match.group("body"))
        try:
            exec(compile(source, f"{page.name}:block{number}", "exec"), namespace)
        except Exception as error:  # the block that failed is what a reader needs
            raise AssertionError(f"{page.name}, python block {number}:\n{source}") from error
