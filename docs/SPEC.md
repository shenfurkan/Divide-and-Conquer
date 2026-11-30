# `dac` specification: data model, configuration, CLI, MCP

## 1. Data model (owned by `dac.core`)

### 1.1 Modules and edges

```text
ModuleId      dotted name without the root prefix, validated ([a-z_][a-z0-9_]*)(\.[a-z_][a-z0-9_]*)*
ModuleFacts   id, path, lines, is_package, kind = normal | facade | shim, docstring_head,
              side_effects: [SourceSpan], public_names: [str]
EdgeKind      eager | lazy | type_only | string | config | doc
Confidence    exact | probable | ambiguous          (string/doc edges only; import edges are exact)
Edge          source: ModuleId, target: ModuleId, attribute: str | None, kind, confidence,
              span: SourceSpan, via: import | mock_patch | monkeypatch | importlib | dunder_import
                                   | lazy_map | dispatch_table | entry_point | markdown
```

A `mock.patch("a.b.f")` edge records `target = a.b`, `attribute = "f"`; the interception check
(ALGORITHMS §5) needs both.

### 1.2 Plan file (`dac-plan.json`, schema version 1)

```json
{
  "schema": "dac-plan/1",
  "root": "mypkg",
  "layers": [
    {"rank": 0, "packages": ["core", "contracts"]},
    {"rank": 1, "packages": ["kernels"]},
    {"rank": 2, "packages": ["artifacts", "ingestion"]},
    {"rank": 3, "packages": ["analysis", "vetting", "workflows"]},
    {"rank": 4, "packages": ["cli", "reporting", "commands"]}
  ],
  "edge_kinds_enforced": ["eager", "lazy", "string"],
  "moves": {
    "transit_fit_mcmc_worker": {"new": "analysis.transit_fit.samplers.emcee.worker",
                                "owner": "P4", "reason": "rule:transit_fit"}
  },
  "keep": ["_resources"],
  "deletes": ["legacy_reader"],
  "cuts": [{"source": "artifacts.inputs.loader", "target": "ingestion.missions.products.fits",
            "reason": "pass the reader in"}],
  "facades": {"inputs": {"owner": "W4", "remove_by": "2027-01-15", "callers": 12}},
  "repairs": [
    {"id": "R2", "class": "leaf-down",
     "edge": {"source": "analysis.planet.phasecurve.physics_diagnostics",
              "target": "vetting.ellipsoidal"},
     "action": "move vetting.ellipsoidal -> kernels.stellar.ellipsoidal", "owner": "P4"}
  ],
  "metrics_before": {"upward_edges": 122, "package_scc": 2, "pc_all": 0.124, "flat_files": 293}
}
```

Order inside each layer's `packages` list is the intra-layer order (left is lower). `moves`
keys are sorted; the file is written with stable ordering so diffs are reviewable.

### 1.3 Findings (`dac verify` output, `dac-verify/1`)

```text
Finding   check = identity | documentation | reference | interception | architecture
                | fresh_import | tests,
          severity = error | warning, module, path, line, message, expected, actual
```

`dac verify` prints the findings as text or JSON (`--json`). The old tree is read through
`git archive`, never checked out. Import checks run project code, which can write to the working
tree. Use `--imports none` for static verification without executing the project.

## 2. Configuration (`[tool.dac]` in `pyproject.toml`, `dac.toml`, or `--config PATH`)

Implemented in M0: `root`, `layers`, `enforce`, `exempt`, `package_depth`, `baseline`,
`exclude`, `deprecated` (table of old module = replacement), `inventory` (output, extra
paths and reference heuristics); unknown keys are refused, and
layer, exempt or replacement entries that match no module are refused too. Precedence is
`--config PATH`, then `dac.toml`, then `pyproject.toml [tool.dac]`. The rest of this section is the planned full format.

```toml
[project]
root = "src/mypkg"            # package directory to modularise
exclude = ["**/_vendor/**", "crosscheck/**/receipts/**"]
history_paths = ["docs/decisions.md"]   # mentions here are history, never rewritten

[layers]                        # or: import from import-linter / tach config
order = [["core", "contracts"], ["kernels"], ["artifacts", "ingestion"],
         ["analysis", "vetting", "workflows"], ["cli", "reporting", "commands"]]
enforce = ["eager", "lazy", "string"]

[naming]
max_depth = 4
strip_family_prefix = true
init_policy = "docstring-only"

[[rules]]                       # first match wins; pins override rules
match = '^transit_fit_mcmc_(?P<leaf>\w+)$'
target = "analysis.transit_fit.samplers.emcee.{leaf}"

[[rules]]
docstring = '(?i)schema validation'
target = "artifacts.schemas"

[pins]
"_resources" = "keep"

[weight]
entry_points = ["import mypkg", "mypkg --help"]
heavy = ["astropy", "scipy", "jax", "numpyro", "emcee", "dynesty", "libcst"]

[verify]
tests = "affected"              # affected | none | all
quiet_tree_only = ["tests/test_*resume*.py"]
```

## 3. CLI

| Command | Does | Writes |
|---|---|---|
| `dac scan` | build the reference graph, facts, weights; cache by file hash | `.dac/cache/` |
| `dac stats` | (implemented) three graph scopes, package coupling, levels, Lakos metrics | nothing |
| `dac impact MODULE [--outside]` | (implemented) reverse closure by layer; `--outside` adds `import_roots` imports | nothing |
| `dac contracts` | (implemented) import-linter/tach forbidden, independence and layer contracts | nothing |
| `dac report [--format markdown\|dot\|mermaid]` | (implemented) architecture report | stdout |
| `dac dsm [--html]` | (implemented) partitioned matrix, SCC blocks, topological order | stdout |
| `dac map [--output FILE] [--json]` | (implemented) self-contained HTML: declared flow (`[tool.dac.map] flow`, every target resolved or exit 2), top-level packages per layer with cycles marked, one page per package (modules, public symbols, docstring summaries, crossing dependencies both ways), search; schema `dac-map/1` for `--json` | stdout, or a file outside the project (inside is refused) |
| `dac trend [--limit N]` | (implemented) metrics per commit through `git archive`; working tree untouched | nothing |
| `dac cluster [--cochange]` | (implemented) Louvain proposal, TurboMQ quality, ARI agreement (advisory) | nothing |
| `dac place [--rules RULES]` | (implemented) rule table + greedy bounds -> draft `dac-place/1` | stdout, nothing written |
| `dac plan status PLAN [--require-done]` | (implemented) each move, delete and cut: done, pending, duplicated or lost in today's tree | nothing; exit 1 on lost steps, or on any open step with `--require-done` |
| `dac plan check PLAN [--runtime-init] [--outside]` | (implemented) apply the plan to the graph, then: unknown sources, collisions, invalid and weak names, unplaced flat modules, target-tree layer violations and cycles, each with the owners it touches; edit files and shared-owner conflicts; solo/joint violations; `--runtime-init` adds initialiser edges; `--outside` adds `import_roots` edits | nothing; exit 1 on errors or violations |
| `dac plan compare A B` | (implemented) metrics and violations of two plans on one scan | nothing |
| `dac mcp` | (implemented) MCP 2025-06-18 stdio server with `check`, `stats`, `impact`, `plan_check`, `move`, `verify`, `plan_briefs` | stdout |
| `dac plan briefs PLAN --owners N` | (implemented) N disjoint owner briefs, generated deterministically | stdout, nothing written |
| `dac move PLAN` | (implemented) dry run: full unified diff, ambiguous-string list, entry-point rewrites | stdout, nothing written |
| `dac move PLAN --apply` | (implemented) apply the plan atomically, only on a clean git tree; refuse only violations the move creates, report pre-existing ones as kept; git is the undo | the repository |
| `dac verify PLAN [--before REV] [--imports moved\|all\|none]` | (implemented) identity, documentation, references, interception, architecture and fresh import; the old tree is read through `git archive` | stdout, nothing written |
| `dac check` | (implemented) CI gate: layers, cycles, external and unresolved imports, deprecated paths and module shape; optional baseline | nothing; `--tighten-baseline` is the sole baseline writer (first creation and resolved-entry removal) |
| `dac skeleton` | (implemented) cluster and first-docstring-line source index | configured `skeleton.output` text file, replaced atomically |
| `dac inventory` | (implemented) static navigation: per-file definitions, import scopes and dynamic references | configured `inventory.output` JSON file, replaced atomically |

Exit codes: 0 success, 1 findings, 2 usage or configuration error, 3 internal error. Analysis
commands with a machine-readable result accept `--json`; text renderers (`report`, `dsm`) print
their format to stdout.

`dac` is installed as `divide-and-conquer` (command `dac`) or run from a checkout (`bin/dac ...`
or `PYTHONPATH=src python -m dac`). The library interface `dac.api` has one function per
implemented command (`check`, `stats`, `quality`, `names`, `impact`, `contracts`, `report`,
`dsm`, `trend`, `cluster`, `place`, `plan_check`, `plan_status`, `plan_compare`, plus `load`),
returning the same result objects without printing (`move`, `verify` and `plan_briefs` included). Implemented
in M0: `dac check [--project P] [--json] [--files FILE ...] [--tighten-baseline |
--no-baseline]`. There is no warning level: an issue is an error or it is
accepted explicitly in the baseline.

## 4. MCP tools (for agents)

The stdio server (`dac mcp`, protocol 2025-06-18) exposes the analysis and move commands as
tools. A tool returns the same JSON object the CLI prints with `--json`, in `structuredContent`
and as a text block. A request that cannot run returns a tool result with `isError: true`; a
completed analysis returns its payload (for `verify`, `ok: false` when findings exist).

| Tool | Input | Output |
|---|---|---|
| `check` | project | violations, baseline state |
| `stats` | project | scopes, coupling, levels, Lakos metrics |
| `impact` | project, module | reverse closure by layer, optional outside references |
| `plan_check` | project, plan | target-tree check, edit owners, solo/joint violations |
| `move` | project, plan, apply (default false) | dry run unless `apply: true`; `--apply` still refuses a dirty or non-git tree |
| `verify` | project, plan, before, imports | identity, documentation, references, interception, architecture, fresh import |
| `plan_briefs` | project, plan, owners, outside, runtime_init | N disjoint briefs as `dac-briefs/1` |

An agent may call `move` with `apply: true` only after reviewing the dry-run diff and only on a
clean git tree; the clean-tree check is enforced by the same code as the CLI, and git is the
undo. The migration acceptance fixture (`tests/interfaces/test_mcp.py`) uses no other tool.
