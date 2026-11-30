"""Typed dependency edges.

The kind matters: a cycle hidden in function bodies is still a cycle at run time, while an
import under `if TYPE_CHECKING:` never executes. Metrics therefore always name the edge kinds
they were computed on.
"""

from dataclasses import dataclass
from enum import StrEnum

from ..location import SourceSpan


class EdgeKind(StrEnum):
    """When the import executes."""

    EAGER = "eager"
    """At import time of the importing module (module level, class bodies, top-level if/try)."""
    LAZY = "lazy"
    """Inside a function body: when the function is first called."""
    TYPE_ONLY = "type_only"
    """Under `if TYPE_CHECKING:`: never at run time."""


@dataclass(frozen=True, slots=True, order=True)
class Edge:
    """`source` imports `target` (both absolute module names inside the project)."""

    source: str
    target: str
    kind: EdgeKind
    span: SourceSpan
    public_api: bool = False
