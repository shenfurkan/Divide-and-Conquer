<p align="center"><img src="docs/dac-banner.png" width="660" alt="DAC: Divide and Conquer"></p>

Plan, apply and prove large Python modularisations.

Layering tools tell you that a boundary is broken. `dac` takes the next step: it reads the
project's real import graph, computes a complete target package tree, moves every module in one
transaction, rewrites the imports and exact string references that follow them, and then checks
the moved tree against the commit it came from.

Status: `0.0.1`, alpha. The full path below is implemented: analysis, placement drafts, plan
checks, dry-run and applied moves, verification, ownership briefs and the MCP server.
`docs/ROADMAP.md` records acceptance evidence and the remaining work.

## Why `dac`

A large Python package usually grows flat before it grows layered. Splitting it by hand is slow
and error-prone because a reference to a module is not only an `import` statement:

- imports can be absolute or relative, eager, function-local or under `TYPE_CHECKING`;
- tests patch `pkg.mod.function` by string with `mock.patch` and `monkeypatch.setattr`;
- `importlib.import_module` and `__import__` hide module names in arguments;
- lazy `__getattr__` maps and dispatch tables name modules as data;
- `pyproject.toml` entry points name a module path;
- moving one module can create a package cycle that only appears after twenty other moves.

A single missed reference turns a refactor into a runtime defect, and parallel editors turn it
into lost work. `dac` makes the mechanical part one reviewable unit:

- **Plan before editing.** The target tree is checked on paper: collisions, weak names,
  unplaced modules, layer violations and package cycles are reported before any file changes.
- **Move in one transaction.** The default is a unified-diff dry run. `--apply` requires a clean
  git tree and either writes every change or rolls back.
- **Prove the result.** `dac verify` compares every moved definition with the old commit, finds
  stale imports and patch targets, re-checks the layers, and imports the moved modules in fresh
  processes in several orders.
- **Keep the boundary honest.** Analysis, briefs, static verification and a move dry run are read-only.
   `dac move --apply`, `dac check --tighten-baseline`, `dac skeleton` and `dac inventory`
   write only when requested; `skeleton` and `inventory` replace just their configured output.

`dac` is not a replacement for import-linter or tach. `dac contracts` reads their contract files
and evaluates the contract kinds it supports; `dac check` is the layer gate; `dac move`, `verify`
and the plan commands are what those checkers do not provide.

## Pipeline

```
scan -> place (optional) -> plan check -> move -> verify
```

| Stage | Command | What it does |
|---|---|---|
| Scan | (inside every command) | Builds module facts and typed edges. Three scopes are reported: `eager`, `eager+init` and `runtime+init`; type-only imports never run and are excluded from the runtime scopes. |
| Place | `dac place` | Applies `[[rules]]` and `[pins]` with a greedy solver and prints a draft placement. Advisory; nothing is written. |
| Plan | `dac plan check` | Applies a `dac-plan/1` file to the graph without editing files and reports unknown sources, collisions, invalid names, unplaced modules, target-tree violations and cycles, affected files and shared owners. |
| Move | `dac move` | Computes every new path and every rewritten source. Prints a unified diff; `--apply` writes on a clean git tree. |
| Verify | `dac verify` | Reads the pre-move tree through `git archive` (never a checkout) and compares it with the current tree. |

## Install

`dac` needs Python 3.11 or newer and has no runtime dependencies; the distribution is
`divide-and-conquer` and both the command and the import name are `dac`. The package is
unpublished. Run one of these commands from this checkout:

```sh
python -m pip install .
# or, as an isolated tool:
uv tool install .
```

To put an editable checkout on `PATH`, run `uv tool install --editable .` from the
this checkout (or pass its absolute path). If the tool directory is not
already on `PATH`, run `uv tool update-shell` once. From an analysed project's root:

```sh
dac check
dac impact core.reader
dac skeleton
dac inventory
```

From a checkout of this repository, without installing:

```sh
bin/dac --version
bin/dac check --project path/to/project
```

`dac quality` runs the analysed project's own ruff and basedpyright; neither is bundled by
default. Point `[tool.dac.tools]` at the project's pinned copies
(`ruff = [".venv/bin/ruff"]`), let uv fetch them (`ruff = ["uvx", "ruff"]`), or install the
convenience extra:

```sh
python -m pip install '.[tools]'
```

A configured tool that cannot start is reported as unavailable and fails `dac quality`; it is
never skipped silently.

## Quick start

### 1. Declare the layers

In `pyproject.toml`, lowest layer first:

```toml
[tool.dac]
root = "src/mypkg"
layers = [["core"], ["kernels"], ["ingestion"], ["analysis"], ["cli"]]
```

Inside one layer, packages are ordered from left to right: a package may import packages listed
before it, never after it. That ordering is what turns "no upward imports" into "no package
cycles". A standalone `dac.toml` with the same keys also works and wins over `pyproject.toml`
when both exist. `--config PATH` wins over both, so the analysed project needs no dac file of
its own.

### 2. Check the current tree

```sh
dac check
```

`dac check` reports upward imports (including function-local and literal dynamic imports),
unregistered modules, deprecated imports and module or package cycles. It also runs configured
external-package, module-shape and unresolved-import rules. Each violation names the rule, the
source locations and a fix; the last line gives the verdict. `--files` limits the report to
findings affecting those files; the whole project is still scanned.

Only a root package's lazy public `__getattr__` import-map edges are exempt from cycle detection.
`dac stats` still includes them in its runtime scope. A literal `import_module("...")` inside
the root module, an eager root import, and an internal package facade remain subject to the gate.

### 3. Adopt an existing codebase

To accept today's violations once and fail only on new ones:

```sh
dac check --tighten-baseline
```

On the first run this creates `.dac/baseline.json` from the current violations and exits 0. On
later runs it keeps only entries that still occur: resolved entries are removed, and a new
violation is reported and is never added to the baseline. `--files` is refused together with
`--tighten-baseline`, because a partial scan cannot prove that an accepted entry is gone.

### 4. Draft a plan

Write placement rules (first match wins, named groups can be substituted):

```toml
# rules.toml
[[rules]]
match = '^(?P<leaf>\w+)_repo$'
target = "data.{leaf}"

[[rules]]
match = '^http_(?P<leaf>\w+)$'
target = "transport.http.{leaf}"

[pins]
"_resources" = "keep"
```

```sh
dac place --project . --rules rules.toml --json > draft.json
```

`dac place` prints a `dac-place/1` draft, not a `dac-plan/1` plan. Review it, then copy its
`moves` and `keep` into a plan file:

```json
{
  "schema": "dac-plan/1",
  "moves": {
    "flat_repo": "data.flat",
    "http_client": "transport.http.client",
    "old_package": "kernels.old_package"
  },
  "keep": ["_resources"]
}
```

A plan can also be written by hand or generated by an agent. `dac plan check plan.json` then
shows the target tree before anything moves:

```sh
dac plan check plan.json --project .
```

It reports plan errors such as unknown sources, destination collisions and invalid names, and
target-tree problems such as unplaced modules, upward imports and package cycles, together with
every file the plan would edit and the files that more than one owner would touch.

### 5. Move

```sh
dac move plan.json --project .            # dry run: unified diff, nothing written
dac move plan.json --project . --apply    # writes, after a clean-git check
```

The dry run shows the full diff, the number of moved modules and every ambiguous string
reference.
`--apply` refuses a non-git directory or a dirty working tree, because git is the undo. It also
refuses a plan whose target tree fails `dac plan check`, a plan with `cuts` or `deletes`, a
rewrite that does not parse, and a rewrite that still imports a moved module. Violations that
already exist in the current tree or are accepted in the baseline do not block a move; they are
reported as kept, and only violations the move creates are refused. Applying an
already-applied plan is a no-op. Existing file permissions are preserved on move and rollback.

### 6. Verify

```sh
dac verify plan.json --project .
```

By default the comparison base is `HEAD` (the commit before the move); use `--before REV` for
another revision. `verify` checks:

- **identity** — every moved definition is AST-identical, with imports normalised;
- **documentation** — docstrings and comments are preserved;
- **reference** — no file still imports an old module name;
- **interception** — no `mock.patch`, `monkeypatch.setattr`, `importlib` or `__import__`
  reference still names an old module;
- **architecture** — the moved tree passes the target layers;
- **fresh_import** — the moved modules import in fresh processes in sorted, reversed and
  depth order.

`--imports moved|all|none` selects what is imported. Import checks execute project code in the
working tree, where it can have side effects. Use `--imports none` for static verification
without executing the project. `--json` prints a `dac-verify/1` report.

### 7. Undo

Because `--apply` only starts from a clean tree, `git status` and `git diff` show exactly what
the move did. Restore tracked files with `git restore .`, then remove the new paths named in the
dry-run report or by `git status`. Nothing else touched the project.

### 8. Pre-commit and CI

The repository ships `.pre-commit-hooks.yaml` with one hook, `dac-check`, whose entry is
`dac check --files`; add it to a project's pre-commit configuration as usual. In CI, run
`dac check` (with a committed baseline if the project has accepted debt). At the end of a
migration, `dac plan status plan.json --require-done` fails while any planned step is still
open.

## Commands

Every analysis and move command accepts `--project DIR` (default `.`); `dac mcp` takes the
project per tool call. Analysis commands with a machine-readable result accept `--json`.

| Command | Purpose | Writes to the project |
|---|---|---|
| `dac check` | Layers, cycles, imports and module shape; optional baseline ratchet. | Nothing, except `--tighten-baseline` (the sole baseline writer). |
| `dac stats` | Cycles, propagation cost and sizes across three graph scopes; package coupling (Ca/Ce/instability), levels and Lakos metrics. | Nothing |
| `dac quality` | Runs the project's ruff and basedpyright, maps findings to layers, separates alias-shim references from broken ones. | Nothing |
| `dac names` | Audits names and proposes family packages for a package's flat modules. | Nothing |
| `dac impact MODULE` | Direct and transitive dependants, grouped by layer; `--outside` adds `import_roots` files. | Nothing |
| `dac skeleton` | Refreshes the compact source index: clusters, Python paths and first docstring lines. | The configured `skeleton.output` text file. |
| `dac inventory` | Refreshes the static source/test navigation: definitions, import scopes and dynamic references per file. | The configured `inventory.output` JSON file. |
| `dac contracts` | Evaluates import-linter (`[tool.importlinter]`) or tach (`[tool.tach]`, `tach.toml`) contracts on the real graph. | Nothing |
| `dac report` | Markdown (default), DOT or Mermaid architecture report. | Nothing (stdout) |
| `dac dsm` | Partitioned dependency matrix with cycles as adjacent blocks; `--html` for a standalone table. | Nothing (stdout) |
| `dac map` | One self-contained HTML page: the declared flow, top-level packages in their layers, a page per package (modules, public symbols, docstring summaries, dependencies both ways) and search; `--json` for the model, `--output FILE` outside the project. | Nothing (stdout or a file outside the project) |
| `dac trend` | Metrics for the last commits, each measured on that commit's tracked tree through `git archive`. | Nothing |
| `dac cluster` | Louvain package proposal from imports, or co-change clustering with `--cochange`; agreement with today's packages is reported. | Nothing |
| `dac place` | Draft placement from `[[rules]]` and `[pins]`. | Nothing (stdout) |
| `dac plan check PLAN` | Target-tree check, plan errors, edit owners, solo/joint violations. | Nothing |
| `dac plan status PLAN` | Each move, cut and delete: `done`, `pending`, `duplicated` or `lost`; `--require-done` is a CI gate. | Nothing |
| `dac plan compare A B` | Metrics and violations of two plans on one scan. | Nothing |
| `dac plan briefs PLAN --owners N` | N deterministic, disjoint owner briefs. | Nothing (stdout) |
| `dac move PLAN` | Dry run: full diff, ambiguous strings, entry-point rewrites. | Nothing |
| `dac move PLAN --apply` | Applies the plan atomically after a clean-git check. | The repository (named writer). |
| `dac verify PLAN` | Identity, documentation, references, interception, architecture and fresh imports. | `dac` does not write to the project. Imported code can; `--imports none` skips execution. |
| `dac mcp` | MCP 2025-06-18 server on stdin/stdout. | Nothing directly; its `move` tool can apply. |

Exit codes: `0` success, `1` findings, `2` usage/configuration/refusal error, `3` internal
error. In `dac check` there is no warning level: a finding is either an error or explicitly
accepted in the baseline.

## Configuration

`[tool.dac]` in `pyproject.toml`, a top-level `dac.toml`, or a file given with `--config PATH`
on any command that reads the policy. The order is `--config`, then `dac.toml`, then
`pyproject.toml [tool.dac]`:

```toml
[tool.dac]
root = "src/mypkg"
layers = [["core", "contracts"], ["kernels"], ["ingestion"], ["analysis"], ["cli"]]
enforce = ["eager", "lazy"]
exempt = ["", "__main__"]
package_depth = 1
baseline = ".dac/baseline.json"
exclude = ["**/_vendor/**", "**/generated/**"]
deprecated = { "old_reader" = "ingestion.reader" }
import_roots = ["tests", "scripts"]

[tool.dac.tools]
ruff = ["uvx", "ruff"]
pyright = ["uvx", "basedpyright"]
```

| Key | Meaning |
|---|---|
| `root` | Required. Project-relative directory of the package to modularise, e.g. `src/mypkg`. It must contain `__init__.py`. |
| `layers` | Required. Non-empty list of layers, lowest first. Packages inside a layer are ordered left to right. |
| `enforce` | Edge kinds the gate checks: `eager`, `lazy`, `type_only`. Default: `eager`, `lazy`. |
| `exempt` | Root-relative modules that need no layer. Default: the root package itself and `__main__`. |
| `package_depth` | How many dotted parts below the root form one package bucket. Default: `1`. |
| `baseline` | Baseline path (default `.dac/baseline.json`), or `false` to fail on every finding and disable tightening. |
| `exclude` | Glob patterns, matched against project-relative POSIX paths. `__pycache__` is always skipped. |
| `deprecated` | Either a table mapping old module prefixes to replacements, or an array of exact project-relative retired paths that must stay absent. |
| `external_imports` | Table mapping a top-level external package to absolute source-module prefixes allowed to import it, e.g. `{ engine = ["mypkg.vetting.adapter"] }`. A rule must match an import, and each allowed prefix must cover a source module. Private targets (including `from engine import _name`) are always refused. Eager, function-local, literal dynamic and type-only imports are checked. |
| `resolve_imports` | List of local top-level packages to resolve under the source directory. A named package must exist; imports of a missing module inside it are refused without importing Python code. |
| `max_module_lines` | Physical source line limit per module. |
| `max_root_modules` | Limit for `.py` files directly inside the root package, including `__init__.py` and `__main__.py` when present. |
| `max_module_shims` | Limit for modules assigning to `sys.modules[__name__]`, including imports of `sys` or its cache under an alias. |
| `max_internal_facades` | Limit for internal package initialisers that import their own children on enforced edges, excluding the root package. |
| `skeleton.output` | Project-relative `.txt` destination; required for `dac skeleton`. |
| `skeleton.cluster_map` | Optional project-relative JSON file with an ordered `clusters` table of `{ "purpose": "One line.", "modules": ["pkg/path/*.py"] }`. Globs are relative to the source directory. Each cluster must match source files and no file may belong to two clusters; only assigned files are listed. By default, the root package is indexed by its immediate package/module groups. |
| `inventory.output` | Project-relative `.json` destination; required for `dac inventory`. |
| `inventory.paths` | Extra project-relative files or directories scanned with the source package, e.g. `["tests", "scripts/check.py"]`. A missing or non-Python entry is refused. |
| `inventory.dynamic_calls` | Callable names whose call sites are recorded as navigation references (default `["__import__", "import_module"]`). |
| `inventory.literal_prefixes` | String-constant prefixes that name a source, test or resource path (default `["src/", "tests/"]`). |
| `import_roots` | Extra directories where tests, scripts or tools import the package; used by `--outside`, `plan briefs` and the quality report. |
| `tools` | Commands for `ruff` and `pyright`. Each is a list, not a shell string. |
| `map.flow` | Optional, for `dac map`: ordered steps `{ name, target, group }`, where `target` is `package.module:function` or `package.module:Class.method` with the absolute module name. A target the code does not define (renamed, moved, or only re-exported there) stops the command with exit 2, so the declared flow cannot go stale. |

Unknown keys are refused. A layer or exempt entry that matches no module, or a deprecated
replacement that does not exist, is also refused, so a typo cannot silently weaken the check.
Shape limits are optional non-negative integers; zero forbids the counted shape.
`--tighten-baseline` is the only baseline writer.

## Plan file (`dac-plan/1`)

A plan is JSON. Names are root-relative dotted module names; a source that names a package moves
its whole subtree, and a more specific move inside that subtree wins.

```json
{
  "schema": "dac-plan/1",
  "moves": {
    "flat_worker": {"new": "analysis.worker", "owner": "P4", "reason": "rule:worker"},
    "old_package": "kernels.old_package"
  },
  "keep": ["_resources"],
  "layers": [["core"], ["kernels"], ["analysis"], ["cli"]],
  "cuts": [{"source": "analysis.loader", "target": "ingestion.fits", "reason": "inject the reader"}],
  "deletes": ["legacy_reader"]
}
```

| Field | Meaning |
|---|---|
| `schema` | Must be `dac-plan/1`. |
| `moves` | Required unless `cuts` or `deletes` make an empty plan meaningful. A value is a destination string or an object with `new`, `owner` and `reason`. |
| `keep` | Modules that intentionally stay at the root, so they are not reported as unplaced. |
| `layers` | Optional target layers; defaults to the project configuration. |
| `cuts` | Imports the plan assumes removed, for "what would this repair buy" checks. |
| `deletes` | Modules the plan assumes deleted; their importers are reported as dangling. |

`dac plan check`, `plan status` and `plan compare` understand `cuts` and `deletes`.
`dac move` executes moves only and refuses a plan that contains either. The reserved keys
`root`, `edge_kinds_enforced`, `facades`, `repairs`, `metrics_before` and `generated` are
accepted for format compatibility but are not interpreted yet.

## MCP server

`dac mcp` speaks JSON-RPC 2.0 over stdin/stdout (MCP protocol `2025-06-18`). A completed tool
call returns the same JSON object the CLI prints with `--json`, in `structuredContent` and as a
text block.

| Tool | Input | Output |
|---|---|---|
| `check` | `project` | Violations and baseline state. |
| `stats` | `project` | Scopes, coupling, levels, Lakos metrics. |
| `impact` | `project`, `module` | Reverse closure by layer. |
| `plan_check` | `project`, `plan` | Target-tree check, edit owners, solo/joint violations. |
| `move` | `project`, `plan`, `apply` (default `false`) | Dry run unless `apply: true`; the clean-git check still applies. |
| `verify` | `project`, `plan`, `before`, `imports` | The `dac-verify/1` payload. |
| `plan_briefs` | `project`, `plan`, `owners`, `outside`, `runtime_init` | N disjoint briefs. |

The test fixture in `tests/interfaces/test_mcp.py` is migrated using only `plan_briefs`, `move`
and `verify`, so an agent needs no hand-written shell steps for the mechanical path. An agent
should review the dry-run diff before calling `move` with `apply: true`.

## Python API

Analysis and move functions in `dac.api` return objects instead of printing. `dac skeleton`
is a CLI refresh command.

```python
import dac.api

result = dac.api.check("path/to/project")
for violation in result.new:
    print(violation.message, violation.spans[0])

plan = "plan.json"
report = dac.api.verify(plan, "path/to/project")
assert report.ok
```

Available: `load`, `check`, `stats`, `quality`, `names`, `impact`, `contracts`, `report`, `dsm`,
`trend`, `cluster`, `place`, `plan_check`, `plan_status`, `plan_compare`, `plan_briefs`, `move`
and `verify`. `move(..., apply=True)` writes; the rest do not.

## Guarantees and limits

**Move preconditions.** A move is refused unless the target passes `dac plan check`, the plan
contains only moves (no cuts or deletes), every import reference can be rewritten, every
rewritten Python file compiles, no rewritten file still imports an old module, and — for
`--apply` — the git tree is clean. A failed write restores the in-memory snapshot and removes
paths it created.

**What is rewritten.** Imports (absolute, relative and function-local), Python string literals
that are exact references in known call arguments or mapping values, and entry points in
`[project.scripts]`, `[project.gui-scripts]` and `[project.entry-points.*]`. Empty package
initialisers are created when a destination package needs one. Bytes outside the edited token
spans are preserved, including BOM, encoding and CRLF; an inverse move restores the original
bytes.

**What is reported, not rewritten.** A string that contains a moved module but is not in a known
reference position is listed as ambiguous and left untouched. Documentation, Markdown files and
other prose are not edited. Review the ambiguous list before or after applying.

**What `verify` proves.** It proves that moved definitions and their documentation are unchanged
by AST and token comparison, that no import or patch target still names an old module, that the
target layers hold, and that the modules import. It does not run the project's test suite,
compare numerical output or prove runtime behaviour. Run your tests after a move; `verify`
narrows where a failure can come from, it does not replace them.

**Other limits.** `dac place` is a rule-based draft, not an oracle; plan checks are only as good
as the configured layers and import roots. `dac trend` and `dac cluster --cochange` need git
history, and `dac verify` needs the pre-move revision in git. Fresh-process imports execute
project code; use `--imports none` when that is unwanted.

## Development

The project checks itself: its own `[tool.dac]` layers are in `pyproject.toml`, and the test
suite includes house-rule and self-check tests.

```sh
python -m pytest
bin/dac check --project .
bin/dac quality --project .
```

CI runs ruff, basedpyright, pytest and `bin/dac check` on Python 3.11–3.14, then installs the
built wheel into a fresh environment and runs `dac --version`, a real check and `import dac.api`.

## Documents

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Layer map, package contracts and the rules that enforce them. |
| [docs/SPEC.md](docs/SPEC.md) | Data model, plan file, configuration, CLI and MCP tools. |
| [docs/ALGORITHMS.md](docs/ALGORITHMS.md) | Resolution, string confidence, placement, repairs, interception, AST identity, transaction and metrics. |
| [docs/PRACTICES.md](docs/PRACTICES.md) | Engineering practices inherited from the case-study work. |
| [docs/PARITY.md](docs/PARITY.md) | Feature-by-feature comparison with existing tools. |
| [docs/NAMING.md](docs/NAMING.md) | Naming rules, literature and measured agreement. |
| [docs/SIZE.md](docs/SIZE.md) | Size evidence and the module-size policy. |
| [docs/BOOKS.md](docs/BOOKS.md) | What the book review changed, row by row with its test. |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Milestones with acceptance evidence. |
| [docs/SOURCES.md](docs/SOURCES.md) | Sources behind adopted algorithms and numbers. |

## License

GNU General Public License v3.0. See `LICENSE`.
