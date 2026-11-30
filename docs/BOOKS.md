# What the books changed in the code

A book review done on 2026-11-26 to improve `dac` M0. Each row names the source and locator,
the principle, and what changed in the code (with the test that pins it). Locators are section
titles or chapter numbers of the editions retained in the case-study library.

| # | Source (locator) | Principle | Change in `dac` | Pinned by |
|---|---|---|---|---|
| 1 | Winters et al. 2020, *Software Engineering at Google*, ch. 20 "Static Analysis", Tricorder criteria | Be understandable; be actionable and easy to fix; < 10% *effective* false positives (a correct but confusing message counts as a false positive) | every violation has a cause-first message in layer vocabulary (no rank tuples) and a `fix:` hint | `tests/engine/test_check.py::test_upward_message_names_layers_and_gives_a_fix` |
| 2 | Irving et al. 2021, *Research Software Engineering with Python*, §12.2 (rules from Becker et al. 2016) | State the cause; be spatially correct; specific; reader's vocabulary; no blame; no humour; one vocabulary, kept in one module | all texts live in `core/messages.py`; cycle violations point at the import statements that close the cycle, not at line 1 | `test_cycle_locations_are_the_imports_that_form_it` |
| 3 | Winters et al. 2020, ch. 20, "Scalability" and "Presubmits" | Show results for edited files; integrate into the commit workflow | `dac check --files ...`; the pre-commit hook passes the changed files; a partial run never claims baseline entries are resolved | `test_files_option_reports_only_violations_in_those_files`, `test_partial_run_never_claims_resolved_entries` |
| 4 | Winters et al. 2020, ch. 20, "Compiler Integration" | Never issue warnings: developers ignore them; an issue is an error or is not shown | `dac` has no warning level; a known issue is accepted explicitly in the baseline | design rule (docs/SPEC.md) |
| 5 | Winters et al. 2020, ch. 22 "Large-Scale Changes", "Cleanup"; ch. 15 "Deprecation"; Fowler, *Transitional Architecture* | After a migration, prevent backsliding; old paths must not regain users | `[tool.dac.deprecated]` maps old modules to replacements; any import of them from outside (all edge kinds) is a `deprecated` violation with the replacement as the fix | `test_deprecated_imports_are_reported_with_their_replacement` |
| 6 | Winters et al. 2020, ch. 22, "Barriers to Atomic Changes", "Sharding and Submitting" | Very large changes cannot be atomic; shard them into independently testable pieces, using forwarding aliases during the transition | design: `dac move` gets a sharded mode (forwarding shims with owners and removal dates, then `deprecated` entries); see ALGORITHMS §7 | design (M2) |
| 7 | Riccomini & Ryaboy 2021, *The Missing README*, ch. 4 "Writing Operable Code", "Log and Validate All Configuration", "Keep Configuration Files Clean" | Validate configuration once, early, for logical sense, not only type; delete unused configuration | a layer, exempt or replacement entry that matches no module is refused (exit 2) instead of silently weakening the check; this immediately caught a stale `engine.place` entry in `dac`'s own configuration | `test_misspelt_configuration_is_refused` |
| 8 | Riccomini & Ryaboy 2021, ch. 4, "Use Exceptions", "Be Precise with Exceptions", "Throw Exceptions Early, Catch Exceptions Late" | Precise exception types; raise near the cause, handle at the top | `ConfigError`/`ScanError` raised where detected, handled once in `cli.main` (exit 2); anything else is a visible crash (exit 3) | `test_exit_codes_for_pass_violation_and_configuration_error` |
| 9 | Irving et al. 2021, §13.2 "Code Provenance"; Riccomini & Ryaboy 2021, ch. 4 (log configuration) | A stored result must say what produced it | JSON report carries `dac_version`, `python`, the effective `policy` and the `scan` size; the text report states how many modules and imports were scanned, so a pass on an empty scan is visible | `test_json_report_carries_provenance_and_hints`, `test_summary_counts_edges_by_kind` |
| 10 | Okken 2022, *Python Testing with pytest* (2nd ed.), ch. 12 "Testing Scripts and Applications" | Test a non-installed script by running it in a subprocess and checking its output | the `bin/dac` launcher is tested end to end without `PYTHONPATH` or installation | `tests/interfaces/test_launcher.py` |
| 11 | Winters et al. 2020, ch. 12 "Unit Testing": test via public APIs, test behaviours, clear failure messages, DAMP | Tests describe behaviour through public entry points | tests are named after behaviours and drive `main([...])`, `scan`, `run_check`; oracles were corrected twice when the tool was right and the expectation wrong | test suite |
| 12 | Irving et al. 2021, §1.1.1 "Standard information" | A project says how to cite it | not adopted: this is a code project, not a paper; `README.md` and `LICENSE` state the licence | — |

## Not adopted, with the reason

- **User-level suppression flags** (Winters et al. 2020, ch. 20, "Per-Project Customization"):
  Google removed per-user settings because they hid real problems; `dac` keeps all policy in the
  project configuration and the baseline.
- **Overlay configuration (system, user, job, command line)** (Irving et al. 2021, ch. 10):
  architecture policy belongs to the project, not to a user; only `pyproject.toml` or `dac.toml`
  is read.
- **Logging framework** (Irving et al. 2021, §12.4; Riccomini & Ryaboy 2021, ch. 4): `dac check`
  is a short-lived command whose output is its report; logging arrives with long-running
  commands (`move`, MCP server).
