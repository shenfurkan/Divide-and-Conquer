# Sources checked for `dac` claims

Every definition, formula, threshold or "tool X does Y" statement in `dac` that comes from a
source is logged here with the locator it was read at. Access dates are the date the source was
opened. A claim whose primary source could not be reached is marked **unverified** and is not
implemented.

Status legend: `supported` = primary source states it at the locator; `partly` = only a
secondary source or a worked example states it; `not` = the source does not state it.

Locators under `upstream/` refer to a local, git-ignored study copy; clone the named repository
at the cited commit to reproduce them.

## B6 — levelization

| # | Claim | Source | Locator | Access | Passage |
|---|---|---|---|---|---|
| B6-1 | Items are levelized into rows so that, as far as possible, an item depends on at least one item on the level immediately below, items in one row do not depend on each other, and the lowest row depends on nothing in the current scope. | Structure101, "Levelized Structure Map (LSM)" | https://www.sonarsource.com/structure101/docs/cpa/studio/content/restructure101/lsm | 2026-11-26 | "Items in the LSM are *levelized* into rows, or levels, so that *as far as possible* every item depends on at least one item on the level immediately below it - items in the same row do not depend on each other, and items on the lowest level do not depend on any other items at the same scope." |
| B6-2 | Structure101 can group sets of cyclically dependent items (tangles) into a single visual component. | Structure101, same page | same URL, paragraph beginning "LSM can further enhance…" | 2026-11-26 | "sets of cyclically dependent items (tangles) can be grouped into a single visual component." |
| B6-3 | Level 0 = no dependencies; level 1 = only third-party dependencies; otherwise 1 + max level of dependencies; a namespace involved in a dependency cycle, or using one directly or indirectly, has no level. | NDepend API, `IUser.Level` property | https://www.ndepend.com/API/NDepend.API~NDepend.CodeModel.IUser~Level.html | 2026-11-26 | "Level = 0 : if the namespace doesn't use any other namespace. Level = 1 : if the namespace only uses directly namespace defined in third-party assemblies. Level = 1 + (Max Level over namespace it uses direcly). Level = null : if the namespace is involved in a dependency cycle, or uses directly or indirectly a namespace involved in a dependency cycle." |
| B6-4 | Variance Authority's levelization takes packages in a cycle as one strongly connected unit and assigns a layer to the acyclic graph of those units; inside a cycle no member is below another, so no strict order exists for them. | Variance Authority, "On dependencies", section "A level is derived, not assigned" and section "Cycles have no order" | https://github.com/Variance-Authority/variance-authority/blob/main/docs/on-dependencies.md | 2026-11-26 | "Lakos levelizes a graph that is acyclic, and treats a cycle as something to remove first. Variance takes packages in a cycle as one strongly connected unit, then assigns a layer to the acyclic graph of those units." "Inside a cycle, no member is below another, so the order above does not exist for them." |

`dac` implementation: level 0 for a component with no outgoing internal edge, 1 + maximum level
of its successors, SCC members share one level. Two deviations from B6-3 are deliberate: `dac`
levelizes the project-internal graph, so a component whose only imports are third-party is
level 0 (the tool has no third-party nodes to levelize); and it follows B6-4, so SCC members and
their users get numbers where NDepend returns null. Same-row independence therefore holds only
between components: `dac stats` says on its levels line that a cycle shares one level and its
members may depend on each other.

## B7 — Lakos CCD, ACD, RACD, NCCD

| # | Claim | Source | Locator | Access | Passage |
|---|---|---|---|---|---|
| B7-1 | `DependsOn` counts the components reachable transitively including the component itself; CCD is their sum. | ArchUnit, `LakosMetrics.java` (Apache-2.0) | `upstream/ArchUnit/archunit/src/main/java/com/tngtech/archunit/library/metrics/LakosMetrics.java:29-41`, code at `:60-69` | 2026-11-26 | "every component is assigned a 'dependsOn' value that represents the number of other components that this component can reach transitively, including itself"; code `1 + getNumberOfTransitiveDependencies(...)` summed. |
| B7-2 | ACD = CCD / n; RACD = ACD / n; NCCD = CCD / CCD(balanced binary tree with n nodes). | ArchUnit, same file | `:42-47`, code at `:66-69` | 2026-11-26 | "Average Component Dependency (ACD): The CCD divided by the number of all components"; "Relative Average Component Dependency (RACD): The ACD divided by the number of all components"; "Normalized ... NCCD: The CCD of the system divided by the CCD of a balanced binary tree with the same number of components." |
| B7-3 | Balanced binary tree CCD is built level by level: level 1 has 1 node, each next level `2^(level-1)` nodes, and a node on level L reaches L components (itself plus its ancestors). | ArchUnit, same file | `:77-89` | 2026-11-26 | loop starting `level = 1; maxNodesUpToCurrentLevel = 1; ... maxNodesUpToCurrentLevel += Math.pow(2, level - 1); ccdOfBinaryTree += level;` |
| B7-4 | Worked oracle: chain A->B->C has CCD 6, ACD 2, RACD 2/3, NCCD 6/5; a 7-node balanced tree has CCD 17, NCCD 1; the 6-node cyclic example has CCD 19, NCCD 19/14. | ArchUnit, `LakosMetricsTest.java` (Apache-2.0) | `upstream/ArchUnit/archunit/src/test/java/com/tngtech/archunit/library/metrics/LakosMetricsTest.java:61-66` (7-node tree), `:78-82` (chain), `:92-99` (6-node cycle) | 2026-11-26 | `ExpectedMetrics.ccd(6).acd(2).racd(2 / 3.0).nccd(6 / 5.0)`; `ccd(17)...nccd(1.0)`; `ccd(19)...nccd(19 / 14.0)`. |
| B7-5 | Independent statement of the same definitions (CCD = sum; ACD = CCD/n; NCCD = CCD / binary-tree CCD; CD includes itself). | Dart `lakos` package documentation | https://pub.dev/packages/lakos | 2026-11-26 | "cd: The Component Dependency (CD) is the number of nodes a particular node depends on directly or transitively, including itself." "acd: ... ACD = CCD / numNodes." "nccd: ... CCD divided by a CCD of a binary tree of the same size." |
| B7-6 | Worked ACD values for hand graphs: a 6-component graph has ACD 15/6 = 2.5, its dependency-inversion variant 12/6 = 2, and a 6-component cycle 26/6 = 4.33. | I. Kellner, "The Benefits of Static Code Analysis", hello2morrow deck (linked as whitepaper 68) | https://www.hello2morrow.com/whitepapers/download/68, PDF `StaticCodeAnalysis_SWK_2015-02-04.pdf`, slide 11 ("Metrics for Coupling (John Lakos)") | 2026-11-26 | "ACD = 15/6 = 2,5"; "Dependency Inversion ACD = 12/6 = 2"; "Cycles ACD = 26/6 = 4,33". |

## B8 — impact analysis

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| B8-1 | Impact of an element is the transitive closure of the elements that could be affected by changing it; average impact averages that over elements. | Lattix, "Metrics" | https://docs.lattix.com/lattix/userGuide/Metrics.html, section "Average Impact" | 2026-11-26 | "Impact for an element is calculated as the total number of elements that could be affected if a change is made to this class. More specifically, it is the transitive closure of all elements that could be affected." Worked A->B->C example gives C's impact 2. | supported |

## B9 — baseline tightening

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| B9-1 | A freeze baseline is expected to drop violations that no longer occur, rather than keep them forever. | ArchUnit, `FreezingArchRule.java` (Apache-2.0) | `upstream/ArchUnit/archunit/src/main/java/com/tngtech/archunit/library/freeze/FreezingArchRule.java:127`, `:142-164` | 2026-11-26 | call to `removeObsoleteViolationsFromStoreAndReturnNewViolations(...)`; `log.trace("Removing {} obsolete violations from store: {}", solvedViolations.size(), ...)`. | supported |

`dac check --tighten-baseline` creates the first baseline from the current violations; on later
runs it keeps only `baseline ∩ present`, and adding a new violation is never part of tightening
(an invariant of the command, not a claim about ArchUnit).

## B10 — DSM report

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| B10-1 | In a DSM each subsystem/partition is a row and its corresponding column. | Lattix, "Lattix Architect Data Model" | https://docs.lattix.com/lattix/modelingComplexSystems/Lattix_Architect_Data_Model.html, section "Subsystems and Atoms" | 2026-11-26 | "Each Subsystem or Partition is represented by a row and corresponding column in the DSM." | supported |
| B10-2 | Component partitioning groups strongly connected components into virtual partitions and topological sort orders the groupings so dependencies run one way. | Lattix, "Applying Algorithms" | https://docs.lattix.com/lattix/userGuide/Applying_Algorithms.html, section "Component" | 2026-11-26 | "The Component partitioning algorithm groups strongly connected components into virtual partitions... Once subsystems are grouped, topological sort is used to order them so that dependencies between the groupings go in the same direction." | supported |
| B10-3 | Dependencies above the diagonal of a partitioned DSM are the circular ones. | Lattix, FAQ | https://docs.lattix.com/lattix/faq/FAQ.html, question "How do I detect circular dependencies?" | 2026-11-26 | "All the dependencies above the diagonal are guaranteed to be part of circular dependencies." | supported |

## B11 — Markdown, DOT and Mermaid reporters

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| B11-1 | dependency-cruiser ships Markdown, Mermaid and DOT reporters. | dependency-cruiser (MIT) | `upstream/dependency-cruiser/src/report/markdown.mjs`, `src/report/mermaid.mjs`, `src/report/dot/index.mjs` | 2026-11-26 | `markdown.mjs` builds a Markdown report (`title: "## Forbidden dependency check - results"`); `mermaid.mjs` builds Mermaid nodes/edges; `dot/index.mjs` builds Graphviz DOT output. | supported |
| B11-2 | Mermaid flow edges are written `from-->to`. | dependency-cruiser | `upstream/dependency-cruiser/src/report/mermaid.mjs:10` | 2026-11-26 | `const renderEdge = (pFrom, pTo) => \`${pFrom.node}-->${pTo.node}\`;` | supported |

## B12 — contracts from import-linter and tach

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| B12-1 | import-linter layers are ordered from higher to lower; higher layers may depend on lower ones, not the reverse; same-line modules are one layer; containers make layers relative; parenthesised layers are optional. | import-linter, "Layers" | `upstream/import-linter/docs/contract_types/layers.md`, section "Configuration options" | 2026-11-26 | "Layers contracts enforce a 'layered architecture', where higher layers may depend on lower layers, but not the other way around." "The order is from higher to lower level layers." "Layers wrapped in parentheses ... will be ignored if they are not present in the file system." | supported |
| B12-2 | A forbidden contract checks that source modules do not import forbidden modules, descendants included and indirect imports too by default. | import-linter, "Forbidden" | `upstream/import-linter/docs/contract_types/forbidden.md`, opening paragraph | 2026-11-26 | "Forbidden contracts check that one set of modules is not imported by another set of modules. By default, descendants of each module will be checked... Indirect imports will also be checked." | supported |
| B12-3 | An independence contract checks that its modules have no imports in either direction, even indirectly. | import-linter, "Independence" | `upstream/import-linter/docs/contract_types/independence.md`, opening paragraph | 2026-11-26 | "Independence contracts check that a set of modules do not depend on each other. They do this by checking that there are no imports in any direction between the modules, even indirectly." | supported |
| B12-4 | tach layers are configured highest first, and a module names its layer. | tach, "Layers" | `upstream/tach/docs/usage/configuration.md:173-195` | 2026-11-26 | example `layers = ["ui", "commands", "core"]`; "with `ui` being the highest layer, and `core` being the lowest layer." | supported |

`dac` reads import-linter's higher-to-lower order and reverses it into its own low-to-high
`LayerSpec`; the B12 parity fixture compared both tools on the same broken pairs.

## B13 — plan comparison

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| B13-2 | Lattix supports what-if analysis by hiding dependencies/subsystems before re-partitioning. | Lattix, "Filtering and Configuring Dependencies and Subsystems" | https://docs.lattix.com/lattix/userGuide/Filtering_and_Configuring_Dependencies_and_Subsystems.html, opening paragraph | 2026-11-26 | "As a result, you can do a what if analysis by hiding certain dependencies and subsystems to see its impact on the resulting system." | supported |

## B14 — metric history over commits

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| B14-1 | Architecture-quality tools track metrics over time to expose trends. | Sonargraph-Enterprise, "Using Sonargraph-Enterprise to Track Key Quality Metrics" | https://blog.hello2morrow.com/2024/06/using-sonargraph-enterprise-to-track-key-quality-metrics, opening section | 2026-11-26 | "Sonargraph-Enterprise is designed to allow stake-holders to track important software quality metrics over time... The default time window is 90 days, but also can be changed by creating a new profile." | supported |
| B14-2 | `git archive` writes the tree of a named commit/tree without checking it out. | Git, `git-archive` | https://git-scm.com/docs/git-archive, DESCRIPTION | 2026-11-26 | "Creates an archive of the specified format containing the tree structure for the named tree, and writes it out to the standard output." With a commit ID, the commit time is used. | supported |

`dac trend` extracts each commit with `git archive` into a temporary directory and scans it;
the analysed repository's working tree and index are not touched.

## B15 — MCP server

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| B15-1 | MCP initialization negotiates a protocol version; 2025-06-18 is a protocol version and the server replies with the same version when it supports it. | MCP specification 2025-06-18, "Lifecycle" | https://modelcontextprotocol.io/specification/2025-06-18/basic/lifecycle, "Initialization" and "Version Negotiation" | 2026-11-26 | `"protocolVersion": "2025-06-18"`; "If the server supports the requested protocol version, it MUST respond with the same version." | supported |
| B15-2 | The stdio transport reads newline-delimited JSON-RPC messages from stdin and writes only MCP messages to stdout. | MCP specification 2025-06-18, "Transports" | https://modelcontextprotocol.io/specification/2025-06-18/basic/transports, section "stdio" | 2026-11-26 | "The server reads JSON-RPC messages from its standard input (stdin) and sends messages to its standard output (stdout)... Messages are delimited by newlines... The server MUST NOT write anything to its stdout that is not a valid MCP message." | supported |
| B15-3 | Tools are discovered with `tools/list` and invoked with `tools/call`; a result carries `content`, optional `structuredContent`, and `isError`. | MCP specification 2025-06-18, "Tools" | https://modelcontextprotocol.io/specification/2025-06-18/server/tools, "Listing Tools", "Calling Tools", "Structured Content", "Error Handling" | 2026-11-26 | request `{"method": "tools/list"}`; `tools/call` with `name`/`arguments`; "Structured content is returned as a JSON object in the `structuredContent` field"; execution errors use `"isError": true`. | supported |

## B16 — clustering

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| B16-1 | The per-cluster factor is `CF = mu/(mu + eps/2)`; `dac` reports the sum of CF over clusters as TurboMQ. | Mitchell & Mancoridis, "On the Automatic Modularization of Software Systems Using the Bunch Tool", IEEE TSE 32(3) 193-208, DOI 10.1109/TSE.2006.31 | §2.3 "Measuring MQ", PDF p. 4 | 2026-11-26 | "The MQ measurement for an MDG partitioned into k clusters is calculated by summing the Cluster Factor (CF) for each cluster"; the factor is "a normalized ratio between the total weight of the internal edges ... and half of the total weight of the external edges"; `MQ = sum_i CF_i`, `CF_i = 0 if mu_i = 0`, else `2*mu_i / (2*mu_i + sum_j (eps_i,j + eps_j,i))`. Opened in the downloaded PDF with pypdf (page 4); `upstream/MOSARCH/metrics/TurboMQ.py:42` independently matches the per-cluster factor but divides by the cluster count. | supported |
| B16-2 | Modularity `Q = 1/(2m) * sum_ij [A_ij - k_i*k_j/(2m)] * delta(c_i,c_j)`; local moving uses the gain in eq. 2 and the two phases are local moving then aggregation. | Blondel, Guillaume, Lambiotte, Lefebvre, "Fast unfolding of communities in large networks", J. Stat. Mech. P10008, arXiv:0803.0476 | §2, eq. (1) and (2), and the two-phase description | 2026-11-26 | eq. (1) as above; eq. (2) gives `Delta Q` when moving an isolated node into community `C`; "The second phase ... consists in building a new network whose nodes are now the communities found during the first phase." | supported |
| B16-3 | Modularity measures within-community edges minus the expected fraction under random connections (`Q = sum_i (e_ii - a_i^2)`). | Newman & Girvan, "Finding and evaluating community structure in networks", Phys. Rev. E 69 026113 (2004), arXiv:cond-mat/0308217 | §IV, eq. (5) | 2026-11-26 | "This quantity measures the fraction of the edges in the network that connect vertices of the same type ... minus the expected value of the same quantity in a network with the same community divisions but random connections between the vertices." | supported |
| B16-4 | ARI is the Rand index adjusted for chance, 1.0 for identical partitions up to permutation, about 0 for random labelings, and bounded below by -0.5. | scikit-learn, `adjusted_rand_score` | https://scikit-learn.org/stable/modules/generated/sklearn.metrics.adjusted_rand_score.html | 2026-11-26 | "ARI = (RI - Expected_RI) / (max(RI) - Expected_RI)"; "exactly 1.0 when the clusterings are identical (up to a permutation)"; "bounded below by -0.5"; cites Hubert & Arabie 1985, DOI 10.1007/BF01908075. | supported |

## C3 — package initialisers in the runtime scope

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| C3-1 | Importing a submodule executes the parent package's `__init__.py` first. | Python Language Reference, "The import system" | https://docs.python.org/3/reference/import.html, §5.2.1 "Regular packages" | 2026-11-26 | "When a regular package is imported, this `__init__.py` file is implicitly executed"; "Importing parent.one will implicitly execute parent/__init__.py and parent/one/__init__.py." | supported |
| C3-2 | Importing `foo.bar.baz` imports `foo`, then `foo.bar`, then `foo.bar.baz`. | Python Language Reference, "The import system" | same URL, §5.3 "Searching" | 2026-11-26 | "In this case, Python first tries to import foo, then foo.bar, and finally foo.bar.baz." | supported |

## C6 — move rewriter recommendation

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| C6-1 | `tokenize` is a lexical scanner that returns tokens with start/end positions (including comments and string quotes), and `untokenize` round-trips token type and string but may change spacing. | Python standard library, `tokenize` | https://docs.python.org/3/library/tokenize.html | 2026-11-26 | "The tokenize module provides a lexical scanner for Python source code... The scanner ... returns comments as tokens"; `TokenInfo.start`/`end`; "The result is guaranteed to tokenize back to match the input... The guarantee applies only to the token type and token string as the spacing between tokens (column positions) may change." | supported |
| C6-2 | LibCST parses Python into a concrete syntax tree that keeps all formatting details and is aimed at codemods. | LibCST documentation | https://libcst.readthedocs.io/en/latest/index.html | 2026-11-26 | "LibCST parses Python 3.0 -> 3.13 source code as a CST tree that keeps all formatting details (comments, whitespaces, parentheses, etc). It's useful for building automated refactoring (codemod) applications and linters." | supported |
| C6-3 | LibCST ships a ready RenameCommand. | LibCST (MIT) | `upstream/LibCST/libcst/codemod/commands/rename.py` | 2026-11-26 | file defines the rename codemod command on top of LibCST's scope provider. | supported |
| C6-4 | Slicker rewrites string references such as `mock('flags.flags.myfunc')` and documents the ambiguity problem. | Slicker (MIT) | `upstream/slicker/slicker/replacement.py:39`, `:65` | 2026-11-26 | docstring: "the entire string (which could be a mock or some other literal...)"; `_replace_in_string(node, regex, replacement, file_info)` rewrites string tokens. | supported |
| C6-5 | Rope implements move and rename refactorings with occurrence finding. | Rope (LGPL, study only) | `upstream/rope/rope/refactor/move.py`, `upstream/rope/rope/refactor/rename.py` | 2026-11-26 | module docstrings describe `Move` and `Rename` refactorings. | supported |

## C7 — string references, verify and agent briefs

| # | Claim | Source | Locator | Access | Passage | Status |
|---|---|---|---|---|---|---|
| C7-1 | `unittest.mock.patch` accepts a target string of the form `package.module.ClassName`; the target is imported when the decorated function runs, not at decoration time. | Python standard library, `unittest.mock` | https://docs.python.org/3/library/unittest.mock.html#patch | 2026-11-26 | "target should be a string in the form 'package.module.ClassName'. The target is imported and the specified object replaced with the new object, so the target must be importable from the environment you are calling patch() from. The target is imported when the decorated function is executed, not at decoration time." | supported |
| C7-2 | `pytest.MonkeyPatch.setattr` accepts a string target interpreted as a dotted import path whose last part is the attribute name. | pytest API reference, `MonkeyPatch.setattr` | https://docs.pytest.org/en/stable/reference/reference.html#pytest.MonkeyPatch.setattr | 2026-11-26 | "For convenience, you can specify a string as target which will be interpreted as a dotted import path, with the last part being the attribute name:" followed by the example block `monkeypatch.setattr("os.getcwd", lambda: "/")`. | supported |
| C7-3 | `importlib.import_module(name, package=None)` imports a module by absolute or relative name and returns that module; `__import__` returns the top-level package instead. | Python standard library, `importlib` | https://docs.python.org/3/library/importlib.html#importlib.import_module | 2026-11-26 | "The name argument specifies what module to import in absolute or relative terms (e.g. either pkg.mod or ..mod). If the name is specified in relative terms, then the package argument must be set..." "... The most important difference between these two functions is that import_module() returns the specified package or module (e.g. pkg.mod), while __import__() returns the top-level package or module (e.g. pkg)." | supported |
| C7-4 | An entry-point object reference is either `importable.module` or `importable.module:object.attr`; extras, when present, are a comma-separated list inside square brackets. | Python Packaging User Guide, "Entry points specification" | https://packaging.python.org/en/latest/specifications/entry-points/, sections "Data model" (object reference) and "File format" (extras) | 2026-11-26 | "The object reference points to a Python object. It is either in the form `importable.module`, or `importable.module:object.attr`." "There is also an optional property: the extras are a set of strings identifying optional features..." "If extras are used, they are a comma-separated list inside square brackets." | supported |
| C7-7 | `[project.scripts]`, `[project.gui-scripts]` and the `[project.entry-points]` sub-tables map an entry-point name to an object reference. | Python Packaging User Guide, "`pyproject.toml` specification" | https://packaging.python.org/en/latest/specifications/pyproject-toml/, section "Entry points" | 2026-11-26 | "The `[project.scripts]` table corresponds to the `console_scripts` group in the entry points specification. The key of the table is the name of the entry point and the value is the object reference." "The `[project.gui-scripts]` table corresponds to the `gui_scripts` group... Its format is the same as `[project.scripts]`." "The `[project.entry-points]` table is a collection of tables. Each sub-table's name is an entry point group. The key and value semantics are the same as `[project.scripts]`." | supported |
| C7-5 | `ast.get_docstring(node, clean=True)` returns the docstring of a `FunctionDef`, `AsyncFunctionDef`, `ClassDef` or `Module` node, or `None` when there is no docstring. | Python standard library, `ast` | https://docs.python.org/3/library/ast.html#ast.get_docstring | 2026-11-26 | "Return the docstring of the given node (which must be a FunctionDef, AsyncFunctionDef, ClassDef, or Module node), or None if it has no docstring. If clean is true, clean up the docstring's indentation with inspect.cleandoc()." | supported |
| C7-6 | `compile(source, filename, mode)` compiles source and raises `SyntaxError` when it is not valid Python. | Python standard library, built-in functions | https://docs.python.org/3/library/functions.html#compile | 2026-11-26 | "Compile the source into a code or AST object. Code objects can be executed by exec() or eval()." "This function raises SyntaxError if the compiled source is invalid, including a source containing a null character or that cannot be decoded; ..." (The `dac move` pre-write check uses this in memory; no file is written before it passes.) | supported |

`dac` implementation: M3 rewrites only string tokens whose value is a moved module or a dotted
extension of one and whose position is a known interception call (`mock.patch`,
`monkeypatch.setattr`, `importlib.import_module`, `__import__`) or a mapping value; every other
mention is `ambiguous` and is reported untouched. Entry-point values in `[project.scripts]`,
`[project.gui-scripts]` and `[project.entry-points.*]` follow the same rule. M4 compares the
moved `FunctionDef`/`ClassDef`/assignment nodes with imports and module-name strings normalised,
compares docstrings and comment multisets, re-scans imports and patch strings, checks layers on
the real tree, and imports the moved modules in three orders in fresh processes. M5 briefs are
generated text and write nothing.

Independent verifier pass over C7-1..C7-7 (2026-11-26, separate agent): 7/7 `supported`. The pass
corrected C7-4 (the extras sentence is in "File format", not "Data model") and marked the
ellipses in C7-3 and C7-6; the object-reference and `[project.scripts]` claims are split between
C7-4 and C7-7 so each locator states its own claim.

## C8 — map zoom levels

| # | Claim | Source | Locator | Access | Passage |
|---|---|---|---|---|---|
| C8-1 | The C4 model was created by Simon Brown. | Brown, "The C4 model for visualising software architecture" | https://c4model.com/ (home page) | 2026-11-26 | "This is the official website for the “C4 model for visualising software architecture”, written by its creator Simon Brown." |
| C8-2 | The model has four diagram levels (system context, containers, components, code), and the levels are zoom levels for different audiences. | same | https://c4model.com/diagrams | 2026-11-26 | "(system) context, containers, components, and code"; "The different levels of zoom allow you to tell different stories to different audiences." |
| C8-3 | The code level is optional and is best generated by tooling rather than drawn by hand. | same | https://c4model.com/diagrams/code | 2026-11-26 | "This is very much an optional level of detail and is often available on-demand from tooling such as IDEs." "Ideally this diagram would be automatically generated using tooling (e.g. an IDE or UML modelling tool)" |

`dac` implementation: the page keeps the zoom idea, not the C4 notation. Level 1 is the
project's declared flow (closest to a context view of what the program does), level 2 the
top-level packages in their layers, level 3 a package page with modules and public symbols,
generated from the code as C8-3 recommends. Containers in the C4 sense (separately deployable
units) do not exist inside one Python package, so `dac` has no container level.
