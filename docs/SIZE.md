# How big should a piece be?

"Divide and conquer" raises the obvious question: into pieces of what size? This page collects
what computer scientists and practitioners have said, how strong that evidence is, and the
policy `dac` adopts. Items marked *(to verify)* were found through secondary sources and must be
read at their locator in the original before they are quoted as fact.

## 1. What the literature says

### Routine (function) size

- **McConnell, *Code Complete* (2nd ed., 2004), §7.4 "How Long Can a Routine Be?"** The
  traditional best maximum is one screen or one to two printed pages, roughly 50-150 lines. The
  section surveys studies with mixed results; McConnell's position is that length should follow
  cohesion and complexity, with up to about 100-200 lines acceptable when an algorithm needs it.
  *(to verify: exact wording)*
- Studies summarised there *(to verify against the originals)*:
  - Basili & Perricone (1984): errors per line *decreased* as routine size grew, up to about 200
    lines;
  - Lind & Vairavan (1989): code needed the fewest changes when routines averaged 100-150 lines;
  - Jones (1986): the most error-prone routines in IBM's OS/360 were those above 500 lines.
- Practitioner rules (style guides, not experiments): Google's C++ style guide suggests
  considering a split when a function exceeds about 40 lines; the Linux kernel style asks that
  functions fit in one or two screens; Martin's *Clean Code* argues for very small functions.
  *(to verify: exact numbers and wording)*

### Module / component size

- **Hatton (1997), "Reexamining the Fault Density-Component Size Connection", IEEE Software.**
  Medium-sized components were proportionally more reliable than very small or very large ones:
  a U-shaped fault-density curve with a "sweet spot" (secondary summaries put it near 200-400
  lines; the proposed mechanism is that very small components carry many interface connections).
  *(to verify: the range in the original)*
- **El Emam et al. (2002), "The Optimal Class Size for Object-Oriented Software", IEEE TSE
  28(5).** Re-examined the "optimal size" conjecture on three systems with four size measures:
  no threshold effect, only a **continuous** relationship between size and fault-proneness; the
  earlier optimum is attributed to an artifact of the analyses. Size thresholds can still help to
  *find* the most fault-prone classes.
- *Clean Code* (Martin 2008, ch. 5 "Formatting") reports typical file lengths in well-known Java
  projects of about 200 lines with an upper limit near 500. *(to verify; not confirmed by the
  search)*

### Why any limit at all

- **Miller (1956), "The Magical Number Seven, Plus or Minus Two".** Short-term memory holds a
  small number of chunks; a reader must be able to hold a piece's responsibilities at once.
- **Parnas (1972).** The criterion for a module is the design decision it hides, not its length.
- **Tarr et al. (1999).** Over-separation is as bad as under-separation.
- **Lefever et al. (2021).** Normalised by size, static technical-debt tools mostly reduce to "big
  files are bad"; size alone is a weak signal unless combined with coupling and co-change.

## 2. What this means

1. **There is no proven universal ideal.** The best controlled evidence (El Emam et al. 2002)
   finds no optimum, only that larger units carry more faults in total. Claims of a sweet spot
   are contested.
2. **Size is a detector, not a target.** A threshold is useful to flag the units most worth
   inspecting; it is harmful as a goal, because splitting to hit a number produces `part1/part2`
   files and sibling cycles.
3. **Too small also costs.** Each extra piece adds an interface; that is the mechanism Hatton
   proposed and the over-separation warning of Tarr et al.
4. **The cut follows responsibility.** Divide along a hidden decision (contract, pure kernel, I/O
   adapter, orchestration shell), then check that the pieces are a readable size.

## 3. `dac` policy (defaults, configurable)

| Unit | Inspect above | Fail above | Note |
|---|---|---|---|
| function / method | 100 lines | 200 lines | McConnell's range; a cohesive numerical routine may be justified in the report |
| module | 400 lines | 600 lines | the case-study ceiling (target 200-480); a file within 30 lines of the ceiling carries its rationale |
| package | 2 modules (too small) / 25 modules (too large) | — | balance term in the solver's score, not a hard rule |

- Reports show the **distribution** (median, 90th percentile, max) per layer, before and after,
  never a single average.
- `dac` never proposes a split whose only reason is size; a split proposal names the hidden
  decision of each part and must not create sibling imports.
- The solver's balance term penalises one-module packages and very deep chains as well as
  oversized packages.

## Sources found for this page

- McConnell, *Code Complete* 2nd ed., §7.4 (O'Reilly listing):
  https://oreilly.com/library/view/code-complete-2nd/0735619670/ch07s04.html
- Secondary summary of the routine-length studies: https://dubroy.com/blog/method-length-are-short-methods-actually-worse/
- Hatton 1997 (copy): https://www.Gwern.net/doc/dual-n-back/1997-hatton.pdf ; course summary:
  https://courses.cs.washington.edu/courses/csep503/01wi/lectures/class10/tsld005.htm
- El Emam et al. 2002: https://www.ehealthinformation.ca/web/default/files/wp-files/1074.pdf
- Module size lecture notes: https://www.cs.colostate.edu/~cs530dl/s20/8b3modsize.pdf
