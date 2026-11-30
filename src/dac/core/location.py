"""Source locations attached to every edge and finding."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, order=True)
class SourceSpan:
    """A point in a source file.

    `path` is POSIX and relative to the project directory, `line` is 1-based and `col` is
    0-based (as in `ast`); `str()` prints the conventional 1-based column.
    """

    path: str
    line: int
    col: int

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.col + 1}"
