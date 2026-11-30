# How `dac` names packages and modules

Modularising means choosing names, and names are most of what a reader sees: identifiers make
up about 33% of the tokens and 72% of the characters in the Eclipse code base (Deissenboeck &
Pizka 2006). `dac` therefore treats naming as evidence plus rules: it proposes names from what
the code already says, checks every proposal mechanically, and leaves the judgment calls to a
person or an agent.

## 1. What the literature supports

- **Deissenboeck & Pizka (2006), "Concise and Consistent Naming", Software Quality Journal 14,
  261-282 (ICPC 2015 Most Influential Paper).** A formal model of naming as a bijection between
  concepts and names: one concept, one name (no synonyms), one name, one concept (no homonyms).
  They argue that globally consistent naming cannot be kept during long-term evolution without
  tool support. -> `dac` keeps one word per role across the tree and checks it.
- **Lawrie, Morrell, Feild & Binkley (2007), "Effective identifier names for comprehension and
  memory", ISSE 3, 303-318.** Names made of dictionary words are understood better than single
  letters; well-known abbreviations are often as good as full words. -> single letters are
  flagged; conventional abbreviations (`prf`, `ttv`, `sed`, `bls`) are allowed.
- **Butler, Wermelinger, Yu & Sharp (2010), "Exploring the Influence of Identifier Names on Code
  Quality", CSMR 2010, 156-165.** Flawed identifier names in 60 Java projects are associated
  with code that static analysis rates as low quality. The association is correlational, not
  causal. -> naming problems are reported next to quality findings, not as proof of defects.
- **Parnas (1972)** (see [Size](SIZE.md)): a module is named for the decision it hides, not for
  its place in a processing sequence. -> role names, never step names.
- **PEP 8**: short, all-lowercase module names.
- **Case study**: a package named `io` can shadow the standard library for tools that put the
  package directory on `sys.path`; it was renamed `adapters`.

No empirical study specific to *package* or *module* naming was found in this review (searches
on 2026-11-26); the rules below extend identifier-level findings and are marked as such.

*(Locators for the three papers are to be confirmed against retained copies before quoting.)*

## 2. Rules (`kernels/naming/rules.py`)

| Rule | Severity | Why |
|---|---|---|
| not a Python identifier, or a keyword | invalid | cannot be imported |
| shadows a standard-library module (`io`, `types`, `logging`, ...) | weak | breaks imports for some tools, misleads readers |
| shadows an installed third-party package | weak | same |
| generic (`utils`, `misc`, `helpers`, `manager`, `common`, `base`, ...) | weak | says nothing about the decision owned |
| numbered or step name (`part2`, `step1`, `v3`) | weak | names the order, not the responsibility (Parnas) |
| single letter | weak | Lawrie et al. 2007 |
| repeats its package name (`search/search_bls.py`) | weak | stutter; the path already says it |
| not lowercase | weak | PEP 8 |

## 3. Proposals (`kernels/naming/prefixes.py`)

Evidence, in order of priority:

1. **Top-level package names are the project's decision** (`core`, `kernels`, `ingestion`, ...).
   `dac` never invents layer names.
2. **Family prefixes already in the names.** Splitting flat names on `_` gives a prefix tree. A
   prefix becomes a package when it is a real branching point (two or more large branches, or
   one large branch plus enough loose members); a prefix with a single large branch is merged
   with it, so multi-word names stay together (`transit_fit`, not `transit/fit`). The remaining
   tokens become the module name, so the package name is not repeated inside it.
3. **Role names** for the family head (the module whose name is the family itself, e.g.
   `search.py`): `engine`, `api`, `pipeline`, `contract`, `kernel`, `reader`. The head is flagged
   for a person or agent to choose, because the name alone does not say which role it plays.
4. **Domain vocabulary** from docstrings and identifiers (planned, M6), together with the
   import graph and co-change clusters, to group modules whose names share no prefix.
5. **Renames cost**: a good existing name stays; a path with outside users moves only with a
   `deprecated` entry.

## 4. Measured on the case study

`dac names` on the case-study repository at its pre-migration commit (339 flat modules),
compared with the hand-made target tree for the 250 modules both cover:

| Measure | Result |
|---|---|
| modules placed in a family package | 298 of 339 |
| module (leaf) name equal to the hand choice, family heads excluded | 167 / 201 = 83% |
| pairs of modules put in the same package: precision / recall | 76% / 77% |

Where they disagree is informative: the hand tree grouped `transit_fit` modules by role
(`model/`, `diagnostics/`, `samplers/`), which no name prefix reveals; prefixes, in turn,
proposed sub-packages (`autonomous/run/`, `autonomous/step/`, `aperture_scene/residual/`) where
the hand tree kept one flat package. Prefixes are a strong first signal; role grouping needs the
graph, co-change and docstring signals planned for M6.

## 5. Command

```sh
dac names [--package PKG] [--min-size N] [--json]
```

Reports the proposals for the flat modules directly inside a package (default: the root), the
rule problems of the proposals, path collisions, and the problems of every existing module name.
It never changes files.
