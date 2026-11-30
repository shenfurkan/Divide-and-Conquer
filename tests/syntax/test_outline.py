"""`outline` and `summarize`: docstring summaries and the top-level definitions of a module."""

import pytest

from dac.core.errors import ScanError
from dac.syntax.outline import SUMMARY_LIMIT, outline, summarize

SOURCE = '''"""Fits transit models.

Longer description that is not part of the summary.
"""

import os


def fit(data):
    """Fit one light curve."""


async def stream():
    pass


def _helper():
    """Private helper."""


class Sampler:
    """Draws posterior samples, e.g. with walkers."""

    def run(self):
        pass

    async def resume(self):
        pass


if os.environ:
    def conditional():
        pass
'''


def test_outline_keeps_the_module_summary_and_every_top_level_definition():
    result = outline(SOURCE, "pkg/fit.py")
    assert result.summary == "Fits transit models."
    # Hand count: fit, stream, _helper, Sampler at top level; `conditional` is nested in an `if`.
    assert [(symbol.name, symbol.kind, symbol.line) for symbol in result.symbols] == [
        ("fit", "function", 9), ("stream", "function", 13), ("_helper", "function", 17),
        ("Sampler", "class", 21)]
    sampler = result.symbols[-1]
    assert sampler.members == ("run", "resume")
    assert sampler.summary == "Draws posterior samples, e.g. with walkers."
    assert [symbol.public for symbol in result.symbols] == [True, True, False, True]


def test_a_module_without_a_docstring_has_an_empty_summary():
    assert outline("x = 1\n", "pkg/x.py").summary == ""
    assert summarize(None) == ""
    assert summarize("   ") == ""


def test_the_summary_is_the_first_paragraph_on_one_line():
    # A sentence split would stop at "et al."; the paragraph keeps the whole claim.
    assert summarize("Relation of Smith et al.\n  (2020) for dwarfs.\n\nDetails.") == (
        "Relation of Smith et al. (2020) for dwarfs.")


def test_a_long_paragraph_is_cut_at_a_word_boundary():
    words = "word " * 100
    result = summarize(words)
    assert result.endswith(" ...")
    assert len(result) <= SUMMARY_LIMIT + len(" ...")
    assert result[:-4].split() == ["word"] * len(result[:-4].split())


def test_unparsable_source_raises_a_scan_error_with_its_location():
    with pytest.raises(ScanError, match=r"pkg/bad\.py:1: cannot parse"):
        outline("def (:\n", "pkg/bad.py")
