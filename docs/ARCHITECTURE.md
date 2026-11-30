# Divide and Conquer (`dac`) architecture

This is the readable layer map. The executable truth is `[tool.dac]` in `pyproject.toml`
(the declared order) plus the package and module docstrings in `src/dac/`; `bin/dac check`
fails when an import contradicts them.

## Layers

Lowest first: `core < kernels < syntax < adapters < engine < interfaces`, with `api` last.
Inside one layer the order in `[tool.dac]` is also the allowed import order, which keeps
package cycles at zero.

| Package | Owns | Must not |
|---|---|---|
| `core` | data model, ids, errors, messages, policy and plan types | import anything else of `dac` |
| `kernels` | pure algorithms on `core` types | read files, run processes |
| `syntax` | text in, facts out (parsing and rewriting) | touch the file system |
| `adapters` | files, configuration, stores, git, subprocess runners | contain policy or graph logic |
| `engine` | use cases that combine the above | print, exit, parse arguments, touch files or processes |
| `interfaces` | reports, CLI, MCP | contain logic an `engine` test cannot reach |
| `api` | the library surface: one function per command | print or exit |

Only `adapters` opens files or starts processes. `core`, `kernels`, `syntax` and `engine` stay
free of I/O, so their tests need no temporary repository unless they exercise an adapter.

## Package map

```text
src/dac/
├── core/          data model, ids, errors, messages, policy and plan types
├── kernels/       pure graph, placement, naming, conformance and clustering algorithms
├── syntax/        parsing and rewriting source text
├── adapters/      repository discovery, files, stores, git, subprocess runners
├── engine/        scan, check, place, plan, move, verify, quality, reports' data
├── interfaces/    CLI, MCP server and report renderers
└── api.py         one function per command, returning objects instead of printing
```

`engine` returns data; `interfaces` decides how to print it. Command dispatch is lazy:
`dac --help` imports no `engine` module.

## Rules the structure keeps

- One owner per responsibility. Extend the module that owns a decision before adding a
  function; split along a hidden decision (contract, pure kernel, adapter, use case), never by
  line count.
- `__init__.py` files hold a docstring only (the root also holds `__version__`); only
  `dac.api` re-exports.
- Above 400 lines a module needs a stated reason; 600 is the ceiling (`docs/SIZE.md`).
- Configuration, plan files, baselines and tool output are validated where they are read.
  Expected failures are `DacError` subclasses with a cause and a location; exit codes are
  0 pass, 1 findings, 2 usage or configuration error, 3 crash.
- Tests mirror the source tree. House-rule tests enforce this document's structural claims,
  and `tests/dogfood/test_self_check.py` makes `dac` pass its own layer check.
