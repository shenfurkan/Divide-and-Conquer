# What existing tools do, and where `dac` stands

Features of the tools that check or restructure architectures, from their public documentation
or source (clones live in the local, git-ignored `upstream/`; `upstream/UPSTREAM.md` is the
register). Commercial tools were read from their
documentation only; their behaviour on Python was not tested. `dac` column: **has** (with the
command), **planned** (with the work item when available), or **no** (with the reason).

## 1. Simulating a restructuring before editing code

| Feature | Who has it | Source | `dac` |
|---|---|---|---|
| Move or rename elements in a model, see the effect without touching code | Sonargraph (virtual refactorings), Structure101 (action lists), Lattix (what-if), raysense (`simulate::move_file`) | Sonargraph product page; Structure101 Studio docs "actions"; Lattix "Architecture based re-engineering"; `upstream/raysense/src/simulate.rs` | **has**: `dac plan check` |
| Delete an element in the model | Sonargraph, raysense (`remove_file`) | same | **has**: `dac plan check` `deletes` (B3) |
| Remove ("tear") a dependency in the model | Lattix, raysense (`remove_edge`, `break_cycle`) | same | **has**: `dac plan check` `cuts` (B2) |
| A sequence of steps; implemented steps greyed out, removable | Structure101 action lists | Structure101 docs "actions" | **has**: `dac plan status` (B4) |
| Several alternative plans, compare them | Lattix (what-if by hiding dependencies); Structure101 alternative lists are **unknown** (archive unreachable, live page no longer carries the feature) | Lattix "Filtering and Configuring Dependencies and Subsystems" | **has**: `dac plan compare` (B13) |
| Which owner's part of a parallel plan causes a violation | none found | — | **has**: owners per violation, required edit files and shared conflicts, solo/joint classification (C1, C2) |
| Python execution semantics in the model (function-local, type-only imports, package initialisers, `sys.modules` shims) | none found; raysense and the commercial tools model generic file or class dependencies | — | **has** in `dac check`/`stats`; `dac plan check --runtime-init` (C3) |

## 2. Cycles

| Feature | Who has it | Source | `dac` |
|---|---|---|---|
| Report cycles (module and package level) | all | — | **has**: `dac check`, `dac stats` (three scopes) |
| Suggest the imports to cut | raysense (`break_cycle_recommendations`), uncycle (exact feedback arc set with clingo), sfas (greedy), Lattix (cycle-breaking algorithms) | `upstream/uncycle/uncycle/fas.py`, `upstream/sfas/src/sfas/greedy.py` | **has**: weighted greedy feedback arc set with a minimality pass in every cycle message (A1) |
| Regression mode against an older version | uncycle `--baseline`, ArchUnit freeze | `upstream/uncycle/README.md` | **has**: baseline ratchet in `dac check` |

## 3. Metrics

| Feature | Who has it | Source | `dac` |
|---|---|---|---|
| Propagation cost (DSM visibility) | Lattix, MacCormack et al. 2006 | [Algorithms, §8](ALGORITHMS.md) | **has**: `dac stats` |
| Afferent/efferent coupling, instability, distance from main sequence | jdepend, many | `upstream/jdepend/src/jdepend/framework/JavaPackage.java` | **has**: Ca, Ce, instability and stable-dependencies edges (B5); distance/abstractness not modelled |
| Stable-dependencies rule (depend on more stable) | dependency-cruiser `moreUnstable` | `upstream/dependency-cruiser/src/schema/` | **has**: `dac stats` lists less-stable targets (B5) |
| ACD, NCCD (Lakos) | Sonargraph | Lakos 1996 | **has**: `dac stats` (B7) |
| Levelization | Structure101 LSM, Lakos | Structure101 docs | **has**: `dac stats` (B6) |
| Size distribution and oversize detection | Sonargraph, raysense | — | **has**: `dac stats` (detector, docs/SIZE.md) |
| Trend over history | Sonargraph, Structure101, raysense | — | **has**: `dac trend` over `git archive` snapshots (B14) |
| Health grade (A-F) | raysense | `upstream/raysense/README.md` | no: one weighted grade hides which number moved; `dac` reports the numbers |

## 4. Rules

| Feature | Who has it | Source | `dac` |
|---|---|---|---|
| Layers with order | import-linter, tach, ArchUnit, pytestarch, deply, Sonargraph | upstream | **has**: `[tool.dac] layers`, intra-layer order |
| Forbidden, independence, containers | import-linter, dependency-cruiser | `upstream/import-linter` | **has**: `dac contracts` (B12) |
| Read existing import-linter / tach configuration | — | — | **has**: `[tool.importlinter]`, `[tool.tach]`, `tach.toml` (B12) |
| Rules from a diagram | pytestarch (PlantUML) | `upstream/pytestarch/src/pytestarch/diagram_extension/` | no for now: a TOML list is the single source |
| Accept today's violations, fail only on new | ArchUnit freeze (line-number-insensitive), uncycle `--baseline` | `upstream/ArchUnit/.../freeze/FreezingArchRule.java` | **has**: keys carry no line numbers; `--tighten-baseline` creates the first baseline and drops resolved keys (B9) |
| Type checker findings as evidence | none found | — | **has**: `dac quality` (broken references vs alias shims vs type errors) |

## 5. Views and integration

| Feature | Who has it | Source | `dac` |
|---|---|---|---|
| DSM matrix, partitioned | Lattix, DSMEditor, dtangler | upstream | **has**: `dac dsm [--html]` (B10) |
| Graph exports (DOT, Mermaid), HTML and Markdown reports | dependency-cruiser, pydeps, emerge | `upstream/dependency-cruiser/src/report/` | **has**: `dac report --format markdown|dot|mermaid`, `dac dsm --html` (B10, B11) |
| Impact: what depends on X | Lattix, raysense | — | **has**: `dac impact` (B8) |
| Agent interface (MCP) | raysense | `upstream/raysense/src/mcp.rs` | **has**: `dac mcp`, protocol 2025-06-18 (B15) |
| IDE plugins | Sonargraph, Structure101 | — | no: out of scope; JSON output and the library API are the integration points |
| Library API | import-linter, grimp, pytestarch | — | **has**: `dac.api` |

## 6. Restructuring proposals and execution

| Feature | Who has it | Source | `dac` |
|---|---|---|---|
| Clustering proposals | Lattix, MOSARCH, emerge (Louvain) | `upstream/MOSARCH/` | **has**: `dac cluster` (Louvain; B16) |
| Co-change coupling | raysense, MOSARCH | `upstream/MOSARCH/repo_mining/` | **has**: `dac cluster --cochange` (B16) |
| Name-based family proposals | none found | — | **has**: `dac names` |
| Rules + solver produce a draft placement | Structure101 restructure actions, Lattix reorganize, deply collectors | `upstream/deply/deply/collectors/` | **has**: `dac place --rules` (C5) |
| Apply the moves to the code | rope, LibCST codemods, Slicker, import-surgeon, IDEs (one move at a time) | upstream | **has**: `dac move` (C6) applies a whole plan in one transaction on a clean git tree; imports, exact string references and entry points follow |
| Prove behaviour preserved (AST identity, patch interception) | none found | — | planned: C7 (blocked on C6) |
