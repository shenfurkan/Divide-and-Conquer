# `dac` algorithms

## 1. Static resolution (`io.scan.resolver`)

Goal: map a dotted string `a.b.c` to `(module, attribute)` without importing anything.

1. Longest prefix of `a.b.c` that is a known module wins (`a.b` if `a/b.py` exists).
2. The remainder must be a name bound at module level in that module: `def`, `class`,
   assignment, `import ... as`, or a name in a lazy export map (`__getattr__` table).
3. Re-exports are followed one hop at a time with a visited set (cycles stop).
4. Unresolvable remainders make the reference `ambiguous`.

## 2. String reference confidence (`syntax.strings.classify`)

| Pattern | Confidence |
|---|---|
| first argument of `mock.patch`, `patch.object` target string, `monkeypatch.setattr("a.b.f", ...)`, `importlib.import_module("a.b")`, `__import__("a.b")` that resolves fully | `exact` |
| a dotted literal anywhere else that resolves fully to a module or attribute of the project | `probable` |
| a literal that resolves partly, is built with f-strings or concatenation, or matches a project prefix only | `ambiguous` |

`exact` and `probable` are rewritten; `ambiguous` is listed with its span. Literals in history
files (`[project].history_paths`) and frozen receipts are never rewritten.

## 3. Placement solver (`kernels.placement`)

Input: modules `M`, edges `E` (enforced kinds), rules `R`, pins `P`, layer ranks with
intra-layer order, naming policy.

1. **Seed**: pins first; then the first matching rule per module; unmatched modules get a
   proposal from (a) modularity clustering on `E` plus co-change weights and (b) longest-path
   layering for the rank. Unmatched modules are reported; the solver does not invent names.
2. **Score** a full assignment `A`:
   `S(A) = w1*upward(A) + w2*package_cycles(A) + w3*repairs(A) + w4*churn(A) + w5*weight(A)
          + w6*imbalance(A)`
   where `upward` counts enforced edges from lower to higher rank, `package_cycles` counts
   non-trivial SCCs after collapsing to second-level packages, `repairs` counts distinct
   residual-edge groups, `churn` counts moves of modules already in a correct package,
   `weight` is the eager closure size of the entry points, and `imbalance` penalises
   one-module packages, depth above the limit and very unbalanced siblings (over-separation
   is as bad as under-separation).
3. **Local search**: for each module on a residual upward edge, try (a) the target package of its
   strongest neighbour, (b) one rank lower, (c) the package of the module it imports most; accept
   a change if `S` drops. Repeat until no improvement or an iteration limit.
4. **Residual edges** are grouped by `(source module, target module)` and classified
   (§4). The output is a draft plan plus repairs; humans or agents accept or edit rules and
   re-run. The case study needed four iterations from 122 upward edges to 15.

Complexity: one score evaluation is O(|E|) with incremental updates per move; Tarjan for package
cycles runs on at most a few hundred package nodes.

## 4. Repair classification (`kernels.placement.repairs`)

For a residual edge `u -> v` (u lower than v):

1. **leaf-down**: if `v` (or the attributes of `v` that `u` uses) import only ranks `<= rank(u)`,
   propose moving those definitions down to the lowest package that all their importers reach.
2. **inject**: if the used attribute is a callable or value produced by the upper layer
   (`v` imports ranks above `u`), propose a required parameter on `u`'s function, supplied by the
   upper caller.
3. **re-place**: if moving `u` up (or `v` down) as a whole removes more edges than it adds,
   propose changing the plan instead of code.

Lazy facades and widening allow-lists are never proposed.

## 5. Patch interception (`engine.verify.interception`)

A test patch `mock.patch("pkg.m.f")` is correct only if production code reads `f` through
module `pkg.m` at call time. For each patch target after the move:

1. Find production modules that use `f`: either `import pkg.m` then `pkg.m.f(...)` (intercepted),
   or `from pkg.m import f` (bound at import: **not** intercepted unless the patch happens
   before that import, which tests rarely guarantee).
2. If the defining module moved, the patch must move to the module the consumer reads through.
   A patch of the defining module while consumers import the name directly is reported.
3. Output per patch: `intercepts`, `moved and rewritten`, or `no longer intercepts` with the
   consumer span. This is static and conservative; a test run is still required.

## 6. AST identity (`engine.verify.identity`, `engine.verify.documentation`)

For each definition (function, class, module-level assignment) in a moved module:

1. Parse old and new source and remove `Import`/`ImportFrom` nodes: their destinations are the
   move's job and are proved by the reference scan, not by AST identity.
2. In both trees, replace a string constant that names a moved module (old or new name) with one
   placeholder, so a rewritten `mock.patch` target does not look like a changed constant.
3. Compare `ast.dump(node, annotate_fields=True, include_attributes=False)` per top-level
   definition, in source order.
4. Separately diff module/class/function docstrings and the sorted comment tokens, because AST
   parity cannot see either.

A definition, docstring or comment that differs is an error. There is no repair exemption in the
current implementation; a deliberate edit is not a clean move.

## 7. Transaction (`io.workspace.transaction`)

1. Require a clean git repository; git is the undo.
2. Compute every move and rewrite in memory, compile every touched Python file and re-scan it for
   an import that still names a moved module. Nothing is written if this fails.
3. Hold the bytes and permissions of every touched file in memory. Remove old paths and write
   new bytes in deterministic order, keeping the original permissions. Restore the snapshot on a
   write error.
4. Keep encoding, BOM and newline style by writing the same detected encoding (and no
   `untokenize`).
5. `dac verify --imports none` is a separate static check; the default import check can run
   code with side effects. `apply` never stages a scratch tree. A reverse plan is an ordinary
   plan and restores the bytes, as the round-trip test shows.

### 7.1 Sharded mode for very large changes

Winters et al. (2020, ch. 22) report that past a certain size a change cannot be atomic: the
commit, the review and the affected tests all scale with it, and merge conflicts grow. For
large repositories `dac move --shards` therefore:

1. groups moves into shards along package boundaries, so each shard is independently testable;
2. leaves a forwarding module at each old path (an explicit, owned facade with a removal date in
   the plan), so later shards and unchanged callers keep working;
3. adds every forwarded path to `[tool.dac.deprecated]`, so `dac check` blocks new imports of it
   (no backsliding);
4. deletes the forwarders in a final shard once `dac check` shows no remaining importer.

Small repositories keep the single transaction above.

## 8. Metrics (`kernels.graphalgo`, `kernels.conformance`)

- **Propagation cost**: reachable ordered pairs of distinct modules divided by `n^2`
  (visibility matrix without the diagonal), per graph scope.
- **CCM** (CMU-ISR-08-132): convergent edges `CE` (in code and allowed), divergent `DE` (in code,
  forbidden), absent `AE` (declared dependency, not in code); `CCM = 1 - (AE + DE) / (CE + AE + DE)`.
- **Entry-point weight**: size of the eager closure from each entry point, count of heavy
  third-party roots reached, and the number of barrel hops (`__init__.py` re-exports) on the path.
