"""Read Python source with the interpreter's encoding rules and preserve its original bytes."""

import io
import tokenize
from dataclasses import dataclass
from pathlib import Path

from ...core.errors import ScanError


@dataclass(frozen=True, slots=True)
class SourceFile:
    data: bytes
    encoding: str
    text: str


def read_source(path: Path) -> str:
    """Return the decoded source without normalising line endings."""
    return read_python(path).text


def read_python(path: Path) -> SourceFile:
    """Return the original bytes, detected encoding and decoded source for a rewrite."""
    try:
        data = path.read_bytes()
    except OSError as error:
        raise ScanError(f"{path}: cannot read: {error}") from error
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    except SyntaxError as error:
        raise ScanError(f"{path}: cannot detect encoding: {error}") from error
    try:
        text = data.decode(encoding)
    except (UnicodeDecodeError, LookupError) as error:
        raise ScanError(f"{path}: cannot decode as {encoding}: {error}") from error
    return SourceFile(data, encoding, text)
