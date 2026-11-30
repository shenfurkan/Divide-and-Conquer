"""Entry-point targets in `pyproject.toml`: exact module references follow a move.

Expected texts are the hand-edited TOML; keys, quotes, extras and non-entry sections must stay
byte-identical, so a move cannot rewrite a script name or an unrelated tool table.
"""

from dac.syntax.entrypoints import rewrite_entry_points

SOURCE = '''[project]
name = "demo"

[project.scripts]
demo = "pkg.old.cli:main"

[project.gui-scripts]
gui = 'pkg.old.gui:run'

[project.entry-points."demo.plugins"]
plugin = "pkg.old.plugin:PLUGIN [extra]"

[tool.dac]
root = "src/pkg"
note = "pkg.old.cli:main"
'''

DESTINATIONS = {"pkg.old": "pkg.new", "pkg.old.cli": "pkg.new.cli"}


def test_only_entry_point_modules_are_rewritten():
    rewritten, count, skipped = rewrite_entry_points(SOURCE, DESTINATIONS)
    assert count == 3
    assert skipped == []
    assert 'demo = "pkg.new.cli:main"' in rewritten
    assert "gui = 'pkg.new.gui:run'" in rewritten
    assert 'plugin = "pkg.new.plugin:PLUGIN [extra]"' in rewritten
    assert 'note = "pkg.old.cli:main"' in rewritten
    assert rewritten.replace("pkg.new", "pkg.old") == SOURCE


def test_a_value_with_no_module_target_is_left_alone():
    source = '[project.scripts]\ndemo = "justaname"\n'
    rewritten, count, skipped = rewrite_entry_points(source, DESTINATIONS)
    assert (rewritten, count, skipped) == (source, 0, [])


def test_an_escaped_module_is_reported_not_rewritten():
    source = '[project.scripts]\ndemo = "pkg.ui\\\\u002ecli:main"\n'
    rewritten, count, skipped = rewrite_entry_points(source, {"pkg": "new"})
    assert rewritten == source
    assert count == 0
    assert "escaped" in skipped[0]
