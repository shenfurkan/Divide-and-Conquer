"""Import statements of one module, with when they execute.

Text in, data out: this module parses a string and never opens a file. Candidates are listed
most specific first, because `from pkg import name` imports the submodule `pkg.name` when it
exists and otherwise only reads an attribute of `pkg`; the scan decides which one is real.
"""

import ast
from dataclasses import dataclass

from ...core.errors import ScanError
from ...core.model.edge import EdgeKind


@dataclass(frozen=True, slots=True)
class ImportReference:
    """One imported name: absolute candidate targets, most specific first."""

    candidates: tuple[str, ...]
    kind: EdgeKind
    line: int
    col: int
    end_line: int = 0
    """Last line of the statement (a parenthesised import spans several lines)."""
    required: str = ""
    """Module named by `import`, the base of `from`, or a dynamic target."""
    public_api: bool = False


def collect_imports(source: str, module: str, is_package: bool,
                    filename: str = "<source>", *, dynamic: bool = False) -> list[ImportReference]:
    """All `import` and `from ... import` statements in `source`.

    `module` is the absolute name of the module being parsed; relative imports are resolved
    against its package. A relative import that climbs above the top-level package is skipped,
    because Python rejects it at run time too.
    """
    tree = parse_imports(source, filename)
    return tree_imports(tree, module, is_package, dynamic=dynamic)


def parse_imports(source: str, filename: str) -> ast.Module:
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as error:
        raise ScanError(f"{filename}:{error.lineno}: syntax error: {error.msg}; "
                        "fix the Python syntax and rerun dac") from error


def tree_imports(tree: ast.Module, module: str, is_package: bool, *,
                 dynamic: bool) -> list[ImportReference]:
    collector = _Collector(module, is_package, tree if dynamic else None)
    collector.visit(tree)
    return collector.references


def _is_type_checking(test: ast.expr) -> bool:
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"


def _prefixes(name: str) -> tuple[str, ...]:
    parts = name.split(".")
    return tuple(".".join(parts[:end]) for end in range(len(parts), 0, -1))


class _Collector(ast.NodeVisitor):
    def __init__(self, module: str, is_package: bool, dynamic: ast.Module | None) -> None:
        self.module = module
        self.package = module if is_package else module.rpartition(".")[0]
        self.dynamic = dynamic is not None
        self._maps = {node.targets[0].id: node.value for node in dynamic.body if
                      isinstance(node, ast.Assign) and len(node.targets) == 1
                      and isinstance(node.targets[0], ast.Name)
                      and isinstance(node.value, ast.Dict)} if dynamic is not None else {}
        self._import_aliases = {alias.asname for node in dynamic.body if
                                isinstance(node, ast.ImportFrom) and node.module == "importlib"
                                for alias in node.names if alias.name == "import_module"
                                and alias.asname} if dynamic is not None else set()
        self._locals: dict[str, ast.expr] = {}
        self._public_scope = False
        self.references: list[ImportReference] = []
        self._function_depth = 0
        self._type_only_depth = 0

    def _kind(self) -> EdgeKind:
        # TYPE_CHECKING wins: such an import never runs, wherever it is written.
        if self._type_only_depth:
            return EdgeKind.TYPE_ONLY
        return EdgeKind.LAZY if self._function_depth else EdgeKind.EAGER

    def _add(self, candidates: tuple[str, ...], node: ast.stmt | ast.Call, required: str, *,
             public_api: bool = False) -> None:
        self.references.append(ImportReference(candidates, self._kind(), node.lineno,
                                                node.col_offset,
                                                node.end_lineno or node.lineno,
                                                required, public_api))

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if self.dynamic:
            for expression in (*node.decorator_list, *node.args.defaults,
                               *filter(None, node.args.kw_defaults)):
                self.visit(expression)
        previous_locals, previous_scope = self._locals, self._public_scope
        self._locals = {}
        self._public_scope = node.name == "__getattr__" and not self._function_depth
        self._function_depth += 1
        for statement in node.body:
            if (isinstance(statement, ast.Assign) and len(statement.targets) == 1
                    and isinstance(statement.targets[0], ast.Name)):
                self._locals[statement.targets[0].id] = statement.value
            self.visit(statement)
        self._function_depth -= 1
        self._locals, self._public_scope = previous_locals, previous_scope

    visit_FunctionDef = _visit_function
    visit_AsyncFunctionDef = _visit_function

    def visit_If(self, node: ast.If) -> None:
        if not _is_type_checking(node.test):
            self.generic_visit(node)
            return
        self._type_only_depth += 1
        for statement in node.body:
            self.visit(statement)
        self._type_only_depth -= 1
        for statement in node.orelse:
            self.visit(statement)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            # `import a.b.c` imports a, a.b and a.b.c; the deepest project module is the edge.
            self._add(_prefixes(alias.name), node, alias.name)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        base = self._base(node)
        if base is None:
            return
        for alias in node.names:
            if alias.name == "*":
                self._add(_prefixes(base), node, base)
            else:
                self._add((f"{base}.{alias.name}", *_prefixes(base)), node, base)

    def visit_Call(self, node: ast.Call) -> None:
        if self.dynamic:
            self._dynamic_import(node)
        self.generic_visit(node)

    def _dynamic_import(self, node: ast.Call) -> None:
        func = node.func
        name = func.id if isinstance(func, ast.Name) else (
            func.attr if isinstance(func, ast.Attribute) else "")
        if name not in ("import_module", "__import__") and name not in self._import_aliases:
            return
        keywords = {kw.arg: kw.value for kw in node.keywords}
        first = node.args[0] if node.args else keywords.get("name")
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            values = (first,)
            public_api = False
        else:
            values = self._mapping_values(first)
            public_api = (self._public_scope and self.module == self.package
                          and "." not in self.module)

        package = node.args[1] if len(node.args) > 1 else keywords.get("package")
        base = package.value if isinstance(package, ast.Constant) else self.package
        if isinstance(package, ast.Name) and package.id == "__name__":
            base = self.module
        for item in values:
            value = item.elts[0] if isinstance(item, ast.Tuple) and item.elts else item
            if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
                continue
            target = value.value.lstrip(".")
            level = len(value.value) - len(target)
            if level:
                parts = base.split(".") if isinstance(base, str) and base else []
                if level > len(parts):
                    continue
                target = ".".join([*parts[:len(parts) - level + 1], target]).rstrip(".")
            if target and all(part.isidentifier() for part in target.split(".")):
                self._add(_prefixes(target), node, target, public_api=public_api)

    def _mapping_values(self, argument: ast.expr | None) -> list[ast.expr]:
        if isinstance(argument, ast.Name):
            argument = self._locals.get(argument.id)
        if isinstance(argument, ast.Subscript):
            owner = argument.value
        elif (isinstance(argument, ast.Call) and isinstance(argument.func, ast.Attribute)
              and argument.func.attr == "get"):
            owner = argument.func.value
        else:
            return []
        mapping = self._maps.get(owner.id) if isinstance(owner, ast.Name) else None
        return mapping.values if mapping is not None else []

    def _base(self, node: ast.ImportFrom) -> str | None:
        if node.level == 0:
            return node.module
        parts = self.package.split(".") if self.package else []
        keep = len(parts) - (node.level - 1)
        if keep < 1:
            return None
        base = ".".join(parts[:keep])
        return f"{base}.{node.module}" if node.module else base
