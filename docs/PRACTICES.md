# Practices inherited from the case-study skills

The case-study project kept its engineering recipes as agent "skills". These are the parts that
generalise to `dac`, each with the `dac` feature it becomes.

## 1. Measure three import graphs, never one

From the DSM/SCC fitness skill:

1. **eager with package-init ancestors**: top-level imports plus the `__init__.py` chain Python
   executes automatically;
2. **eager explicit-only**: direct top-level module-to-module imports. Comparing 1 and 2 isolates
   pure `__init__.py` barrel cycles from true module cycles;
3. **all-runtime**: eager + function-local + dynamic `import_module`/`__import__` + facades. A cycle
   hidden in function bodies is still a cycle; propagation cost and SCC size can be several times
   larger here than in the eager graph.

-> `dac scan` stores edge kinds so every metric can be computed on each of the three graphs, and
`dac report` always prints which graph a number belongs to.

## 2. Breaking a true cycle

- **Bottom-of-file compatibility re-exports**: remove them and move callers, tests and patch
  targets to the canonical module. Replacing them with a PEP 562 `__getattr__` only turns an
  eager cycle into a runtime one; it is not a repair.
- **Upward function-local back-edges**: put the shared decision in its owner. Either extract the
  shared data structure, constant or protocol into a lower contract module that both sides import
  downward, or let the lower function return a plain result and let the upper caller apply the
  policy.

-> these are `dac`'s repair classes *leaf-down* and *inject*; a lazy facade is never offered as a
repair.

## 3. Import weight (cold start)

From the import-slimming skill:

- Importing `pkg.sub.leaf` runs `pkg/__init__.py` and `pkg/sub/__init__.py` first. An internal
  `__init__.py` that imports its own submodules (eagerly, inside `__getattr__`, or through
  `importlib`) closes a `pkg <-> pkg.sub` cycle in the runtime graph and inflates every import.
- Never import a heavy module only to read an exception class or a constant: move that name to a
  stdlib-only leaf.
- Module import must not mutate global state, open files or sockets, or require optional
  packages on unrelated paths. Bind host state at activation.
- CLI dispatch maps subcommand names to `(module, handler)` and imports only the selected one.

-> `dac` reports entry-point weight, flags code-bearing or re-exporting internal `__init__.py`
files, and its own CLI follows lazy dispatch (`dac --help` loads no LibCST).

## 4. A pure move is not a repair

From the incremental-migration skill:

- **Separate relocation from behavioural repair.** Preserve definition bodies together with the
  comments and docstrings that state why, units, assumptions and provenance. Assess a numerical
  correction as a repair, never as parity with the old wrong result.
- **Preserve supported surfaces, migrate internal ones.** Keep substitution seams at external
  boundaries (network, archive, tool, clock). A test patching a private calculation is not an
  interface the move must preserve, but a dropped patch seam can still break behaviour that only
  another test exercises.
- **Verification by kind**:

  | Change | Required evidence | Not sufficient |
  |---|---|---|
  | pure relocation | definition-body parity, carried documentation, public/patch identity, consumers pass | imports work, test totals |
  | facade rewrite of a patched name | the patch-using consumers pass | "imports work" |
  | replacement implementation | matched-input comparison plus an independent known answer | the same template both ways |

- AST parity cannot prove documentation survived (docstrings and comments are not part of an
  execution key); read moved documentation in its new place.
- Check import order in one child process per test file that imports each module first in a
  fresh order: an alphabetical walk once hid seven cycles.

-> `dac verify` reports AST identity **and** a comment/docstring diff per moved definition, and
runs fresh-process imports in several orders.

## 5. Transitional code must die

- A facade or re-export is scaffolding; the batch that creates it names its removal batch. A
  warning or a comment alone does not retire it (Google SE, ch. 15, "Compulsory Deprecation").
- "It still works", "someone might need it", "callers will migrate on their own" are not reasons;
  an active caller found by search, or a documented public path, is.

-> facades are plan objects with an owner and a removal date; `dac check` fails after the date.

## 6. Split along a hidden decision, not along length

- Extract where responsibility or information ownership gives a boundary: contract, pure kernel,
  I/O adapter, orchestration shell. Never split by line midpoint or pipeline step, never with
  siblings that import each other.
- A line ceiling detects oversized files; it is not a target. A file left within 30 lines of the
  ceiling carries its rationale.

-> `dac` suggests splits from the call graph and names the hidden decision of each part; it never
proposes `part1`/`part2`.

## 7. Boundaries beyond imports

From the design-change-boundaries, connector-contracts and runtime-conformance skills:

- **Hidden decision test**: vary the decision that is meant to be hidden (storage, order,
  backend) and require that an unchanged consumer still gets the same result.
- **Shared rules**: share the fact or validation, not an unrelated policy; keep conflict and
  precedence visible.
- **Connectors are protocols**: imports can be clean while construction order, callbacks, cursor
  continuation or success semantics disagree. Check through a real producer and consumer pair.
- **Runtime ownership**: static layering does not show which process writes a record, which
  object is aliased across a handoff, or which identity a lock protects.

-> out of scope for the first `dac` versions, but the report states it: "imports conform" is not
"the runtime architecture conforms".

## 8. Concurrency lessons for agent-driven work

From the coordinator and test-design skills and the case study:

- One owner per responsibility and per file; helpers deliver, the coordinator accepts by reading
  the diff and rerunning the named tests (a helper's report is not evidence).
- Checks bound to a source digest or to timing are quiet-tree-only.
- Static analysis is enforced on new findings only, against a reviewed baseline, with low false
  positives (Google SE, ch. 20).
- Tests that name a calculation must fail when it is perturbed; use metamorphic relations where no
  exact oracle exists (`dac`: move then inverse move gives a byte-identical tree; applying a plan
  twice is a no-op).

## 9. Compact code maps for agents

From the stingy-context skill (Ostby 2026, *Stingy Context*, arXiv:2601.19929v2): give an agent
a hierarchy-first skeleton (signatures, contracts, line ranges, no bodies) before full source.
The paper reports 18:1-24:1 compression on one application and does not specify an AST pruning
algorithm; the skill's script is an independent deterministic adaptation, and a skeleton is a
lossy navigation map, never runnable code.

`dac skeleton` writes the project-level index of source paths and docstring summaries.
`dac impact MODULE` shows who imports a module before it moves.
