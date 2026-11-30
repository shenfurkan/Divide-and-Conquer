"""Apply exact string references; an ambiguous one is left for a human.

The token's original quotes, prefix and escapes are kept: only the matched module prefix inside
the literal changes. A reference whose text cannot be found in one token (an implicitly
concatenated literal, for example) is skipped and reported instead of guessed.
"""

import tokenize

from ..source_lines import readline
from .detect import Confidence, StringReference


def rewrite_strings(source: str, references: list[StringReference]) -> tuple[str, int, list[str]]:
    """Return `(text, rewritten count, skipped reasons)` for the exact references."""
    try:
        tokens = list(tokenize.generate_tokens(readline(source)))
    except (tokenize.TokenError, IndentationError) as error:
        return source, 0, [f"cannot tokenize: {error}"]
    at = {token.start: token for token in tokens if token.type == tokenize.STRING}
    edits: list[tuple[int, int, str]] = []
    skipped: list[str] = []
    seen: set[tuple[int, int]] = set()
    for reference in references:
        if reference.confidence is not Confidence.EXACT:
            continue
        token = at.get((reference.line, reference.col))
        if token is None:
            skipped.append(f"line {reference.line}: no single string token to rewrite")
            continue
        if token.start in seen:
            skipped.append(f"line {reference.line}: more than one reference in one literal")
            continue
        text = token.string
        old = reference.old_prefix
        if old not in text:
            skipped.append(f"line {reference.line}: {old!r} is escaped or split in the literal")
            continue
        edits.append((*_token_offsets(source, token),
                      text.replace(old, reference.new_prefix, 1)))
        seen.add(token.start)
    rewritten = source
    for start, end, text in sorted(edits, reverse=True):
        rewritten = rewritten[:start] + text + rewritten[end:]
    return rewritten, len(edits), skipped


def _token_offsets(source: str, token: tokenize.TokenInfo) -> tuple[int, int]:
    starts = [0]
    for text in source.splitlines(keepends=True):
        starts.append(starts[-1] + len(text))
    return starts[token.start[0] - 1] + token.start[1], starts[token.end[0] - 1] + token.end[1]
