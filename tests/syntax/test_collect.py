"""Import collection: kinds (eager, lazy, type-only), lines, relative resolution, syntax errors."""

import pytest

from dac.core.errors import ScanError
from dac.core.model.edge import EdgeKind
from dac.syntax.imports.collect import collect_imports

SOURCE = '''
import os
import pkg.a.b
from . import sibling
from ..core import ids, model
from .sub import *
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pkg.engine import scan

class Holder:
    from pkg.kernels import graph

def deferred():
    from pkg.cli import main
    if TYPE_CHECKING:
        import pkg.hidden
'''


def references(module="pkg.engine.check", is_package=False):
    return [(ref.candidates, ref.kind, ref.line) for ref in
            collect_imports(SOURCE, module, is_package)]


def test_every_import_is_collected_with_its_kind_and_line():
    found = references()
    assert (("os",), EdgeKind.EAGER, 2) in found
    assert (("pkg.a.b", "pkg.a", "pkg"), EdgeKind.EAGER, 3) in found
    assert (("pkg.engine.sibling", "pkg.engine", "pkg"), EdgeKind.EAGER, 4) in found
    assert (("pkg.core.ids", "pkg.core", "pkg"), EdgeKind.EAGER, 5) in found
    assert (("pkg.core.model", "pkg.core", "pkg"), EdgeKind.EAGER, 5) in found
    assert (("pkg.engine.sub", "pkg.engine", "pkg"), EdgeKind.EAGER, 6) in found
    assert (("pkg.engine.scan", "pkg.engine", "pkg"), EdgeKind.TYPE_ONLY, 10) in found
    # A class body runs at import time.
    assert (("pkg.kernels.graph", "pkg.kernels", "pkg"), EdgeKind.EAGER, 13) in found
    assert (("pkg.cli.main", "pkg.cli", "pkg"), EdgeKind.LAZY, 16) in found
    assert (("pkg.hidden", "pkg"), EdgeKind.TYPE_ONLY, 18) in found


def test_relative_imports_resolve_against_the_package_of_an_init():
    found = [ref.candidates[0] for ref in collect_imports("from . import x\n", "pkg.engine", True)]
    assert found == ["pkg.engine.x"]


def test_relative_import_above_the_top_level_is_skipped():
    assert collect_imports("from ... import x\n", "pkg.mod", False) == []


def test_syntax_error_names_the_file_and_line():
    with pytest.raises(ScanError, match=r"broken\.py:2: syntax error"):
        collect_imports("x = 1\ndef (:\n", "pkg.broken", False, filename="broken.py")
