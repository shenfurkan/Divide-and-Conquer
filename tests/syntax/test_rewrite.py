"""Import rewriting by token span: every expected line is the hand-applied rename.

The moved set below is deliberate: `pkg.ui` moves to `pkg.core.ui` and `pkg.ui.x` follows it,
while `pkg.core` stays. Each case names one Python import shape from the M2 acceptance list.
"""

import sysconfig
import tokenize
from pathlib import Path

from dac.syntax.imports.rewrite import rewrite_imports

MODULES = {"pkg", "pkg.core", "pkg.core.ui", "pkg.core.ui.x", "pkg.ui", "pkg.ui.x",
           "pkg.ui.helper", "pkg.app", "pkg.sub", "pkg.sub.mod"}
DESTINATIONS = {"pkg.ui": "pkg.core.ui", "pkg.ui.x": "pkg.core.ui.x",
                "pkg.ui.helper": "pkg.core.ui.helper"}


def rewrite(source, module="pkg.app", is_package=False):
    result = rewrite_imports(source, module, is_package, DESTINATIONS, MODULES)
    return result.text, result.unresolved


def test_absolute_imports_follow_the_module_and_keep_their_aliases():
    source = ("import pkg.ui.x\n"
              "import pkg.ui.x as runner\n"
              "from pkg.ui.x import f as g\n"
              "from pkg.ui import x\n"
              "from pkg import ui\n")
    expected = ("import pkg.core.ui.x\n"
                "import pkg.core.ui.x as runner\n"
                "from pkg.core.ui.x import f as g\n"
                "from pkg.core.ui import x\n"
                "from pkg.core import ui\n")
    assert rewrite(source) == (expected, ())


def test_an_imported_submodule_keeps_its_old_binding_when_its_leaf_renames():
    destinations = {"pkg.oldmod": "pkg.newmod"}
    modules = {"pkg", "pkg.oldmod", "pkg.other"}
    result = rewrite_imports("from pkg import oldmod\n", "pkg.other", False, destinations, modules)
    assert result.text == "from pkg import newmod as oldmod\n"


def test_relative_imports_stay_relative_and_adjust_their_level():
    # pkg.sub.mod stays; pkg.ui moves under pkg.core, so `..ui` becomes `..core.ui`.
    assert rewrite("from ..ui import x\n", "pkg.sub.mod") == \
        ("from ..core.ui import x\n", ())
    # A module that moves with its target keeps the same relative text.
    assert rewrite("from . import helper\n", "pkg.ui", is_package=True) == \
        ("from . import helper\n", ())
    # A relative import written at the old level is re-expressed at the new one.
    assert rewrite("from ..ui import x\n", "pkg.sub.mod")[0].startswith("from ..core.ui")


def test_a_moved_package_imported_as_a_name_moves_the_base():
    assert rewrite("from pkg import ui as interface\n") == \
        ("from pkg.core import ui as interface\n", ())


def test_a_multi_line_parenthesised_import_keeps_its_layout():
    source = "from pkg.ui import (\n    x,\n    helper,\n)\n"
    expected = "from pkg.core.ui import (\n    x,\n    helper,\n)\n"
    assert rewrite(source) == (expected, ())


def test_third_party_and_unmoved_imports_are_byte_identical():
    source = "import os.path\nfrom typing import TYPE_CHECKING\nfrom pkg.core import ui\n"
    assert rewrite(source) == (source, ())


def test_names_moving_to_different_packages_are_reported_not_guessed():
    destinations = {"pkg.a": "pkg.one.a", "pkg.b": "pkg.two.b"}
    modules = {"pkg", "pkg.a", "pkg.b", "pkg.app"}
    result = rewrite_imports("from pkg import a, b\n", "pkg.app", False, destinations, modules)
    assert result.text == "from pkg import a, b\n"
    assert result.unresolved
    assert "different packages" in result.unresolved[0]


def test_forward_then_inverse_restores_the_original_text():
    sources = [
        ("from pkg.ui import x\n", "pkg.app"),
        ("from pkg.ui.x import f as g\n", "pkg.app"),
        ("from pkg import ui\n", "pkg.app"),
        ("from ..ui import x\n", "pkg.sub.mod"),
    ]
    inverse = {new: old for old, new in DESTINATIONS.items()}
    for source, module in sources:
        forward = rewrite_imports(source, module, False, DESTINATIONS, MODULES).text
        back = rewrite_imports(forward, module, False, inverse, MODULES).text
        assert back == source, (source, forward, back)


def test_a_raise_from_is_not_a_from_import():
    source = ('def guarded():\n'
              '    try:\n'
              '        return 1\n'
              '    except ValueError as exc:\n'
              '        raise RuntimeError("failed") from exc\n')
    assert rewrite(source) == (source, ())


def test_a_yield_from_is_not_a_from_import():
    source = "def rows(items):\n    yield from items\n"
    assert rewrite(source) == (source, ())


def test_from_words_in_strings_and_comments_are_not_imports():
    source = ('# from pkg.ui import x\n'
              'TEXT = "from pkg.ui import x"\n')
    assert rewrite(source) == (source, ())


def test_a_backslash_continued_import_is_rewritten():
    source = "from pkg.ui import \\\n    x\n"
    assert rewrite(source) == ("from pkg.core.ui import \\\n    x\n", ())


def test_imports_start_after_a_semicolon_and_after_a_colon():
    source = ("import os; from pkg.ui import x\n"
              "if os.name: from pkg.ui import x\n")
    expected = ("import os; from pkg.core.ui import x\n"
                "if os.name: from pkg.core.ui import x\n")
    assert rewrite(source) == (expected, ())


def test_an_import_at_the_start_of_a_block_or_after_a_comment_is_rewritten():
    source = ("# a comment-only header\n"
              "from pkg.ui import x\n"
              "\n"
              "def load():\n"
              "    from pkg.ui import x\n"
              "    return x\n")
    expected = ("# a comment-only header\n"
                "from pkg.core.ui import x\n"
                "\n"
                "def load():\n"
                "    from pkg.core.ui import x\n"
                "    return x\n")
    assert rewrite(source) == (expected, ())


def test_the_whole_stdlib_is_left_byte_identical_with_no_move():
    """Every top-level stdlib module must tokenize as import-free text for an empty plan."""
    root = Path(sysconfig.get_paths()["stdlib"])
    sources = sorted(root.glob("*.py"))
    assert len(sources) > 100, root  # a vacuous sweep would prove nothing
    changed = []
    for path in sources:
        with tokenize.open(path) as handle:
            source = handle.read()
        result = rewrite_imports(source, "stdlib_sweep", False, {}, set())
        if result.unresolved or result.text != source:
            changed.append((path.name, result.unresolved[:1]))
    assert changed == []

