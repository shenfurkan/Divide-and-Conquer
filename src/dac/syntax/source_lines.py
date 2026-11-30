"""A `readline` callable over an in-memory string, so `tokenize` needs no file object.

`syntax` owns text-only parsing and must not import `io` (the house rule treats it as an I/O
module); this is the one adapter-free way to drive `tokenize.generate_tokens`.
"""


def readline(source: str):
    """Return a callable yielding `source`'s lines, then the empty string `tokenize` expects."""
    lines = iter(source.splitlines(keepends=True))
    return lambda: next(lines, "")
