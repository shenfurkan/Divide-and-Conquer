"""Rewrite import statements for a move, leaving every other byte untouched.

Text in, text out: this module never opens a file. A move renames whole modules; an import is
rewritten only when the name it binds resolves to a moved module, and only the span of that
module expression (or the changed imported leaf) is replaced. `tokenize` supplies exact columns,
so formatting, comments, line endings, quotes and aliases survive (`docs/SOURCES.md` C6-1).

Relative imports keep their relative form when the destination is still reachable that way; an
absolute import stays absolute. Both directions are deterministic, so moving a plan and then its
inverse restores the original text (`docs/ALGORITHMS.md` §1).
"""

import tokenize
from collections.abc import Collection, Mapping
from dataclasses import dataclass

from ..source_lines import readline


@dataclass(frozen=True, slots=True)
class TextEdit:
    """Replace `source[start:end]` after all edits are known; coordinates are tokenize's."""

    start: tuple[int, int]
    end: tuple[int, int]
    text: str


@dataclass(frozen=True, slots=True)
class ImportRewrite:
    text: str
    edits: tuple[TextEdit, ...]
    unresolved: tuple[str, ...]
    """Statements whose imported names move to different packages; reported, never guessed."""


@dataclass(frozen=True, slots=True)
class _Alias:
    name: str
    asname: str | None
    span: tuple[tuple[int, int], tuple[int, int]]
    """Start and end of the dotted name, as `(line, col)` pairs."""


def rewrite_imports(source: str, module: str, is_package: bool,
                    destinations: Mapping[str, str],
                    modules: Collection[str]) -> ImportRewrite:
    """Rewrite `source` of `module` so every import of a moved module follows it.

    `destinations` maps absolute module names of the old tree to their new names; `modules`
    holds every module name of the old tree, so `from pkg import leaf` can tell a moved submodule
    from an attribute. Names outside the project are left alone.
    """
    try:
        tokens = [token for token in tokenize.generate_tokens(readline(source))
                  if token.type not in (tokenize.ENCODING, tokenize.COMMENT, tokenize.NL,
                                        tokenize.INDENT, tokenize.DEDENT)]
    except (tokenize.TokenError, IndentationError) as error:
        return ImportRewrite(source, (), (f"{module}: cannot tokenize: {error}",))
    old_package = module if is_package else module.rpartition(".")[0]
    new_module = destinations.get(module, module)
    new_package = new_module if is_package else new_module.rpartition(".")[0]
    known = set(modules)
    edits: list[TextEdit] = []
    unresolved: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.type == tokenize.NAME and token.string == "from" and _opens_statement(tokens,
                                                                                      index):
            end, statement_edits, problem = _from_import(tokens, index, old_package, new_package,
                                                         destinations, known)
            edits += statement_edits
            if problem:
                unresolved.append(problem)
            index = end
            continue
        if token.type == tokenize.NAME and token.string == "import" and _opens_statement(tokens,
                                                                                         index):
            end, statement_edits = _plain_import(tokens, index, destinations, known)
            edits += statement_edits
            index = end
            continue
        index += 1
    return ImportRewrite(_apply(source, edits), tuple(edits), tuple(unresolved))


def _opens_statement(tokens, index: int) -> bool:
    """True when the token starts a statement, not a keyword inside one.

    `raise ... from exc` and `yield from items` spell `from` mid-statement; a scan that keys
    only on the token string reads them as imports and then fails the parse.
    """
    if index == 0:
        return True
    previous = tokens[index - 1]
    return previous.type == tokenize.NEWLINE or (
        previous.type == tokenize.OP and previous.string in (";", ":"))


def _from_import(tokens, start: int, old_package: str, new_package: str,
                 destinations: Mapping[str, str], known: set[str]):
    """One `from ... import ...` statement: (next index, edits, unresolved reason)."""
    index = start + 1
    dots = ""
    parts: list[str] = []
    first: tuple[int, int] | None = None
    last: tuple[int, int] | None = None
    while index < len(tokens):
        token = tokens[index]
        if token.type == tokenize.NAME and token.string == "import":
            break
        if token.type == tokenize.OP and token.string and set(token.string) == {"."}:
            if not parts:
                dots += token.string  # only the leading dots set the relative level
        elif token.type == tokenize.NAME:
            parts.append(token.string)
        else:
            return index, [], f"line {tokens[start].start[0]}: cannot parse from-import"
        first = first or token.start
        last = token.end
        index += 1
    if first is None or last is None or index >= len(tokens):
        return index, [], f"line {tokens[start].start[0]}: incomplete from-import"
    base = _absolute(old_package, len(dots), ".".join(parts))
    if base is None:
        return index, [], None
    if base not in known and len(dots) == 0:
        return _skip_statement(tokens, index), [], None
    aliases, index = _from_aliases(tokens, index + 1)
    new_base = destinations.get(base, base)
    targets: dict[str, str] = {}
    for alias in aliases:
        if alias.name == "*":
            continue
        target = f"{base}.{alias.name}"
        if target in known:
            targets[alias.name] = destinations.get(target, target)
    parents = {(targets[alias.name].rpartition(".")[0]
                if alias.name in targets else new_base)
               for alias in aliases if alias.name != "*"}
    if len(parents) > 1:
        line = tokens[start].start[0]
        return _skip_statement(tokens, index), [], (
            f"line {line}: imported names move to different packages "
            f"({', '.join(sorted(parents))})")
    parent = next(iter(parents), new_base)
    base_text = _relative_expression(parent, new_package) if len(dots) else parent
    edits: list[TextEdit] = []
    if base_text != dots + ".".join(parts):
        edits.append(TextEdit(first, last, base_text))
    for alias in aliases:
        if alias.name == "*":
            continue
        target = targets.get(alias.name)
        if target is None:
            continue
        leaf = target.rpartition(".")[2]
        if leaf != alias.name:
            replacement = leaf if alias.asname else f"{leaf} as {alias.name}"
            edits.append(TextEdit(alias.span[0], alias.span[1], replacement))
    return index, edits, None


def _plain_import(tokens, start: int, destinations: Mapping[str, str],
                  known: set[str]):
    """One `import a.b as c, d` statement: (next index, edits)."""
    aliases, index = _plain_aliases(tokens, start + 1)
    edits: list[TextEdit] = []
    for name, _asname, span in aliases:
        if name in known and name in destinations:
            edits.append(TextEdit(span[0], span[1], destinations[name]))
    return index, edits


def _skip_statement(tokens, index: int) -> int:
    while index < len(tokens) and tokens[index].type not in (tokenize.NEWLINE,
                                                             tokenize.ENDMARKER):
        if tokens[index].type == tokenize.OP and tokens[index].string == ";":
            return index + 1
        index += 1
    return index + 1


def _plain_aliases(tokens, index: int):
    aliases: list[tuple[str, str | None, tuple[tuple[int, int], tuple[int, int]]]] = []
    while index < len(tokens):
        token = tokens[index]
        if token.type in (tokenize.NEWLINE, tokenize.ENDMARKER):
            return aliases, index + 1
        if token.type == tokenize.OP and token.string == ";":
            return aliases, index + 1
        if token.type != tokenize.NAME:
            index += 1
            continue
        parts = [token.string]
        first, last = token.start, token.end
        index += 1
        while (index + 1 < len(tokens) and tokens[index].type == tokenize.OP
               and tokens[index].string == "." and tokens[index + 1].type == tokenize.NAME):
            parts.append(tokens[index + 1].string)
            last = tokens[index + 1].end
            index += 2
        asname = None
        if (index + 1 < len(tokens) and tokens[index].type == tokenize.NAME
                and tokens[index].string == "as" and tokens[index + 1].type == tokenize.NAME):
            asname = tokens[index + 1].string
            index += 2
        aliases.append((".".join(parts), asname, (first, last)))
    return aliases, index


def _from_aliases(tokens, index: int):
    aliases: list[_Alias] = []
    depth = 0
    while index < len(tokens):
        token = tokens[index]
        if token.type in (tokenize.NEWLINE, tokenize.ENDMARKER) and depth == 0:
            return aliases, index + 1
        if token.type == tokenize.OP and token.string == ";" and depth == 0:
            return aliases, index + 1
        if token.type == tokenize.OP and token.string == "(":
            depth += 1
            index += 1
            continue
        if token.type == tokenize.OP and token.string == ")":
            depth = max(0, depth - 1)
            index += 1
            continue
        if token.type == tokenize.NAME or (token.type == tokenize.OP and token.string == "*"):
            name = token.string
            span = (token.start, token.end)
            asname = None
            index += 1
            if (index + 1 < len(tokens) and tokens[index].type == tokenize.NAME
                    and tokens[index].string == "as" and tokens[index + 1].type == tokenize.NAME):
                asname = tokens[index + 1].string
                index += 2
            aliases.append(_Alias(name, asname, span))
            continue
        index += 1
    return aliases, index


def _absolute(package: str, level: int, module: str) -> str | None:
    if level == 0:
        return module
    parts = package.split(".") if package else []
    keep = len(parts) - (level - 1)
    if keep < 1:
        return None
    base = parts[:keep]
    if module:
        base.append(module)
    return ".".join(base)


def _relative_expression(base: str, package: str) -> str:
    """The shortest `from ...` module expression that names `base` from `package`."""
    package_parts = package.split(".") if package else []
    base_parts = base.split(".") if base else []
    common = 0
    while (common < len(package_parts) and common < len(base_parts)
           and package_parts[common] == base_parts[common]):
        common += 1
    level = len(package_parts) - common + 1
    tail = ".".join(base_parts[common:])
    return "." * level + tail


def _apply(source: str, edits: list[TextEdit]) -> str:
    if not edits:
        return source
    starts = [0]
    for line in source.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))

    def offset(position: tuple[int, int]) -> int:
        line, column = position
        return starts[line - 1] + column

    text = source
    for edit in sorted(edits, key=lambda item: (item.start, item.end), reverse=True):
        text = text[:offset(edit.start)] + edit.text + text[offset(edit.end):]
    return text
