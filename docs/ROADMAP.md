# `dac` roadmap, testing and evaluation

Each milestone ends with a release that is useful on its own. Acceptance is measured, not
claimed: every item names its evidence.

## M0 — skeleton and dogfood gate — done 2026-11-25

- Repository with the package tree of `docs/ARCHITECTURE.md` (empty modules with contracts),
  `pyproject.toml`, CI (ruff, type check, tests).
- `dac check` stub that enforces the `dac` layer order on itself using a minimal import
  collector.
- **Accept**: CI fails when a test fixture adds an upward import inside `dac`.
- **Evidence (2026-11-25)**: 42 tests pass (`python -m pytest`, Python 3.14); `bin/dac check`
  on `dac` itself passes with a non-vacuous scan (>= 30 edges, >= 40 modules asserted); seeded
  upward, lazy-upward, unregistered, module-cycle and package-cycle fixtures are reported; the
  baseline ratchet accepts known violations, fails on new ones and reports resolved ones;
  renaming the root package leaves every violation key unchanged; `dac --help` imports no
  engine module. Standard library only.
- **Book review (2026-11-26, docs/BOOKS.md)**: actionable cause-first messages from one catalog,
  cycle locations at the real imports, stale-configuration refusal, `deprecated` (no
  backsliding), `--files` for pre-commit, provenance in the JSON report, an end-to-end launcher
  test. 56 tests pass.

- **Tools and naming (2026-11-26)**: `dac stats` (three graph scopes, propagation cost),
  `dac quality` (runs the target's ruff and basedpyright, maps findings to layers, separates
  alias-shim references from broken ones), `dac names` (docs/NAMING.md; on the case study 83% leaf
  agreement, 76%/77% pair precision/recall against the hand tree).
- **First real trial (2026-11-26)**: `dac quality` on a copy of the case study's test tree
  (ruff 0; basedpyright 3,007 findings; 369 s, 2.8 GB peak). The first classifier called 551
  findings broken references; 548 were not: 62 read through `sys.modules` alias shims, 431
  were attributes of class instances, 45 were dynamic third-party attributes. After narrowing
  (module-level references inside the project only) 3 remain, and all 3 were confirmed as
  `ImportError` at run time: references a move had retargeted to the wrong module. Effective
  false-positive rate on this trial: 0 of 3 (Tricorder target < 10%).
- **`dac plan check` (2026-11-26)**: the case study's six-owner parallel move map (423 moves,
  plus 47 earlier moves recovered by matching top-level definitions) checked on the
  pre-wave commit predicted 19 upward/package violations in the target tree. After the wave,
  4 remained; both remaining upward edges were among the 19, and the 15 others were the ones
  the owners repaired during the wave. The two remaining package cycles were not named as
  such: one follows from the two predicted upward edges; the other runs through a root
  module the trial had exempted.
- **Library (2026-11-26)**: packaged as `divide-et-impera` (now `divide-and-conquer`; hatchling,
  no dependencies, command `dac`, `py.typed`), with `dac.api` as the library interface. The
  built wheel installed into a
  fresh virtual environment runs `dac --version`, checks this repository from outside the
  checkout and imports `dac.api` from site-packages; CI repeats that on every push. 93 tests
  pass.
- **Work list round (2026-11-26, A1, B1-B4)**: cycle messages name the fewest imports
  to change (weighted feedback arc set, minimal; 200 random graphs); plans take `cuts` and
  `deletes` (what a repair buys, what a deletion breaks, with file and line); `dac plan status`
  judges each step against today's tree: on a live 464-step plan 462 done and 2 lost, both
  real deviations the plan had not recorded. `docs/PARITY.md` compares 33 features with
  Sonargraph, Structure101, Lattix, raysense, ArchUnit, jdepend, dependency-cruiser and others.
  112 tests pass.
- **Parity and plan round (2026-11-26, B6-B16, C1-C5)**: 178 tests pass; results are summarised
  below and sources are recorded in [Sources](SOURCES.md).
  - B6 levels on the condensation with SCC members sharing one level; hand cases and live stats.
  - B7 Lakos CCD/ACD/RACD/NCCD matching the ArchUnit worked examples on chain, tree and cycle.
  - B8 `dac impact` reverse closure equals a BFS oracle, grouped by layer.
  - B9 `check --tighten-baseline` creates the first baseline, then drops resolved keys and
    never accepts new ones.
  - B10 partitioned DSM (text/HTML) orders the condensation and blocks each SCC.
  - B11 Markdown, DOT and Mermaid reports with golden files and CLI/API wiring.
  - B12 import-linter/tach contracts: 2 kept / 3 broken with identical pairs on the parity fixture.
  - B13 `plan compare` shows two plans' metrics and violations side by side.
  - B14 `trend` measures each commit through `git archive`; the working tree is untouched.
  - B15 MCP 2025-06-18 stdio server returns the CLI's JSON for check, stats, impact and plan check.
  - B16 Louvain proposals (TurboMQ reported as quality): 8 clusters on 79 modules, ARI 0.067.
  - C1 edit ownership: a two-owner plan on the dac tree needs 7 files, 1 shared.
  - C2 solo/joint classification: a cycle that needs both owners is reported as joint.
  - C3 `plan check --runtime-init` finds an initialiser-only cycle after projection.
  - C4 `--outside` adds test/script imports to plan edits and impact.
  - C5 `dac place` rules + greedy bounds: 17/17 modules placed on a pydeps snapshot, 10/17 in the hand tree.

## M1 — scan, place, plan check (2-3 weeks)

- `core.model`, `kernels.graphalgo`, `syntax.imports.collect`, `io.scan`, `engine.scan`,
  `kernels.placement` (rules, ranks, score, greedy solver, repairs), `engine.place`,
  `engine.plan.check`, text/Markdown reports.
- **Status (2026-11-26)**: `dac place` (rules + greedy bounds) and the plan check exist; the
  draft is printed, never written into the project. `dac place` on a 17-module `pydeps` snapshot
  placed 17/17 modules, 10/17 into the hand target package, and reported the empty target layer.
  The private case study is not available, so its acceptance is not yet met.
- **Accept**: on the case-study repository the output reproduces the hand-built result (343
  modules placed, 0 missing, 0 collision, residual upward edges listed with the same repair
  classes) in under 30 seconds; on 3 open-source repositories the draft plan is produced without
  crashes and every unmatched module is reported.

## M2 — move: imports only (2 weeks)

- `syntax.imports.rewrite`, `engine.move.{compute,apply,packages}`, `io.workspace.transaction`,
  `dac move [--apply]` (the default is a dry run).
- **Status (2026-11-26)**: implemented with the stdlib `tokenize` rewriter; see
  [Algorithms](ALGORITHMS.md).
  `dac move PLAN` prints a unified diff and `--apply` writes only on a clean git tree.
  `tests/engine/test_move.py` covers the dry run, the inverse move restoring identical bytes
  (including CRLF and BOM), a package becoming its own subpackage, relative imports, submodule
  aliases, dirty/non-git refusal, ambiguous strings left untouched, an unresolved import
  aborting before any write, a writer failure rolling back, and a second apply being a no-op.
  The migrated package imports in a fresh interpreter (the package/subpackage test runs
  `import pkg.a.inner.m`); no fixture test suite is shipped yet. SOURCES C6-1..C6-5.
- **Accept**: metamorphic tests: plan then inverse plan gives a byte-identical tree on all
  fixtures (CRLF, BOM, mixed quoting); applying a plan twice is a no-op; fixture test suites pass
  after the move.

## M3 — string references (2 weeks)

- `syntax.strings.*`, `syntax.exports.lazy_maps`, `io.scan.{resolver,docs,config}`.
- **Status (2026-11-26)**: `syntax/strings/{detect,rewrite}.py` rewrite exact references in a
  token span and report ambiguous ones; `syntax/entrypoints.py` rewrites `[project.scripts]`,
  `[project.gui-scripts]` and `[project.entry-points.*]` targets in `pyproject.toml`.
  `tests/syntax/test_strings.py` covers `mock.patch`, `monkeypatch.setattr`, `importlib`,
  `__import__`, lazy maps, dispatch keys, plain data strings, quote style and implicit
  concatenation; `tests/syntax/test_entrypoints.py` covers the three tables and module-only
  references. A history file (`docs/decisions.md`) is byte-identical after a move
  (`tests/engine/test_move.py`). SOURCES C7-1..C7-4 and C7-7.
- **Accept**: on fixtures with `mock.patch`, `monkeypatch.setattr`, `importlib`, `__import__`,
  lazy maps, dispatch tables and entry points, every `exact` reference is rewritten, every
  `ambiguous` one is listed and untouched; history paths are never edited.

## M4 — verify (2 weeks)

- `syntax.identity`, `syntax.documentation`, `engine.verify.*`, `io.runners.*`.
- **Status (2026-11-26)**: `dac verify PLAN [--before REV] [--imports moved|all|none]` reads the
  old tree through `git archive`, never checks it out, and returns `dac-verify/1`.
  `tests/engine/test_verify.py` seeds each acceptance defect and asserts the finding: changed
  constant (identity), dropped docstring (documentation), stale patch (interception), upward
  import (architecture) and an import-order dependency (three fresh-process orders). A clean move
  passes and the working tree is byte-identical. SOURCES C7-5..C7-6, B14-2.
- **Accept**: seeded defects are caught: a changed constant in a moved body (identity), a
  dropped docstring (documentation), a patch that stops intercepting (interception), an upward
  import (architecture), an import-order dependency (fresh import in several orders).

## M5 — agents (2 weeks)

- `engine.plan.{waves,briefs}`, `syntax.skeleton`, `interfaces.mcp.server`.
- **Status (2026-11-26)**: `dac plan briefs PLAN --owners N` prints N deterministic, disjoint
  briefs (nothing is written); the same payload is the MCP `plan_briefs` tool. The MCP server
  also exposes `move` (dry run unless `apply: true`; the clean-git precondition still applies)
  and `verify`. `tests/interfaces/test_mcp.py::test_a_fixture_is_migrated_through_mcp_alone`
  migrates a committed fixture using only `plan_briefs`, `move` and `verify` and verifies the
  result. The private case study is absent, so the substitute is the fixture; `syntax.skeleton`
  and wave scheduling remain unbuilt because the implemented move engine makes them unnecessary
  for this acceptance path.
- **Accept**: a coordinator agent using only the MCP tools migrates a fixture repository with
  zero lost edits and zero hand-written prompts; agent diffs are re-verified by `dac verify`.

## M6 — weight, co-change, clustering (2 weeks)

- `io.weight.entrypoints`, `io.git.history`, `kernels.clustering.*`, score terms for weight and
  balance.
- **Status (2026-11-26)**: co-change pairs and Louvain clustering with TurboMQ/ARI are
  implemented (B16); entry-point weight and the balance score terms remain.
- **Accept**: entry-point weight before/after is reported; on a repository with git history the
  clustering proposal agrees with the hand rules on a stated fraction of modules (measured, not
  assumed).

## Testing strategy

- **Unit**: one test module per source module; kernels are tested with small synthetic graphs
  and exact expected values (SCC sets, propagation cost of a known DAG, CCM of a hand example).
- **Syntax**: golden-file tests: input source, instructions, expected output source, byte for
  byte.
- **Metamorphic**: inverse-move identity; idempotence; renaming the root package changes every
  output path and nothing else.
- **Fixture repositories** under `tests/fixtures/repos/`: flat root with 30 modules, a hidden
  runtime cycle, a barrel `__init__.py`, patch-heavy tests, lazy export maps, CRLF and BOM files,
  a namespace package.
- **Fault injection**: interrupted transaction (no partial writes), unreadable file, syntax error
  in one module (reported, nothing moved).
- **Dogfood**: `dac check` on `dac` in every CI run; later `dac verify` on `dac`'s own moves.

## Evaluation (for release notes)

- Corpus: the case-study repository plus 3-5 open-source Python projects with a flat or tangled
  root, chosen by stated criteria (module count, tests present, permissive licence).
- Measures: wall time scan/place/move/verify; residual upward edges before/after; package SCCs;
  propagation cost per graph scope; entry-point weight; ambiguous strings count; tests passing
  before/after; human or agent interventions needed.
- Baselines: manual migration effort recorded in the case study (agent hours, lost edits, cycle
  regressions), PyCharm/rope move on a sample, and Slicker on the same sample where it runs.
- Threats to validity: corpus size, rule tuning on the same repositories, dynamic imports the
  static analysis cannot see.

## Open decisions

- Release: PyPI name `divide-and-conquer` availability; repository remote, first commit and tag
  (maintainer decisions).
- Own config vs reading import-linter/tach configs as the layer source of truth.
- Solver: greedy + local search first; ILP only if measured plans on >1,000 modules are poor.
