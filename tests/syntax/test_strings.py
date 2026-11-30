"""String references: exact ones follow a move, ambiguous ones are reported untouched.

Expected values are the literal substitution by hand; the contexts cover the M3 acceptance list
(mock.patch, monkeypatch, importlib, __import__, a lazy map, a dispatch key and plain data).
"""

from dac.syntax.strings.detect import Confidence, detect_strings
from dac.syntax.strings.rewrite import rewrite_strings

DESTINATIONS = {"pkg.old": "pkg.new", "pkg.old.sub": "pkg.new.sub"}
SOURCE = '''"""Docs mention pkg.old but are not a reference."""

from unittest import mock

with mock.patch("pkg.old.f"):
    pass

monkeypatch.setattr("pkg.old.Cls.method", 1)
importlib.import_module("pkg.old")
__import__("pkg.old.sub")
LAZY = {"thing": "pkg.old"}
DISPATCH = {"pkg.old": "pkg.old"}
DATA = "pkg.old"
'''


def test_exact_reference_positions_are_rewritten_and_ambiguous_ones_are_not():
    references = detect_strings(SOURCE, DESTINATIONS)
    rewritten, count, skipped = rewrite_strings(SOURCE, references)
    assert count == 6
    assert skipped == []
    assert 'mock.patch("pkg.new.f")' in rewritten
    assert 'monkeypatch.setattr("pkg.new.Cls.method", 1)' in rewritten
    assert 'importlib.import_module("pkg.new")' in rewritten
    assert '__import__("pkg.new.sub")' in rewritten
    assert 'LAZY = {"thing": "pkg.new"}' in rewritten
    # A mapping value is a reference position; its key is ambiguous.
    assert 'DISPATCH = {"pkg.old": "pkg.new"}' in rewritten
    assert 'DATA = "pkg.new"' not in rewritten
    assert 'DATA = "pkg.old"' in rewritten
    assert 'Docs mention pkg.old' in rewritten
    ambiguous = {(item.value, item.via) for item in references
                 if item.confidence is Confidence.AMBIGUOUS}
    assert ambiguous == {("pkg.old", "dispatch_table_key"), ("pkg.old", "ambiguous")}


def test_replacement_keeps_the_quote_style_and_the_attribute_suffix():
    source = "mock.patch('pkg.old.sub.f')\n"
    reference = detect_strings(source, DESTINATIONS)[0]
    rewritten, count, _ = rewrite_strings(source, [reference])
    assert rewritten == "mock.patch('pkg.new.sub.f')\n"
    assert count == 1


def test_a_moved_module_is_not_found_inside_an_unrelated_literal():
    assert detect_strings('DATA = "other.pkg.old"\n', DESTINATIONS) == []


def test_an_implicitly_concatenated_literal_is_reported_not_rewritten():
    source = 'mock.patch("pkg." "old.f")\n'
    reference = detect_strings(source, DESTINATIONS)[0]
    rewritten, count, skipped = rewrite_strings(source, [reference])
    assert rewritten == source
    assert count == 0
    assert skipped
    assert "escaped or split" in skipped[0]


def test_mock_patch_object_target_is_exact():
    source = 'with mock.patch.object(Thing, "pkg.old.sub.f"):\n    pass\n'
    reference = detect_strings(source, DESTINATIONS)[0]
    rewritten, count, _ = rewrite_strings(source, [reference])
    assert reference.via == "mock_patch"
    assert rewritten == 'with mock.patch.object(Thing, "pkg.new.sub.f"):\n    pass\n'
    assert count == 1
