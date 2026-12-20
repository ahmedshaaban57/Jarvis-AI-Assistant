# Jarvis code checks

Checked the Windows work copy on 17 December 2026. Dependency checks used the six direct packages listed in `requirements.txt` at their installed work-copy versions.

## Changes from the review

- **Imported Nmap reports.** The XML parser now accepts the ordinary bare Nmap document type and rejects extended document-type or entity declarations before parsing. A test checks both paths with synthetic XML. No Nmap command was run.
- **Invisible characters in source.** The key cleanup pattern used literal Unicode direction control characters in the source. It now uses explicit escapes. The existing cleanup test also checks that those characters are still stripped from a synthetic value.

## Results

| Tool | Result |
| --- | --- |
| Ruff 0.17.7 | 158 findings before and after. All are style or unused-symbol findings from the enabled rules. |
| Bandit 1.9.4 | 132 before, 131 after. The final count is 3 high, 23 medium and 105 low, with zero scan errors. The scan excluded tests and local runtime folders. |
| pip-audit 2.10.1 | Six installed direct requirement versions checked against the PyPI advisory service. Zero returned advisories. |
| Pyright 1.1.414 | 86 files checked, with 234 errors and zero warnings both times. There are 19 unresolved imports, including optional integrations. Most other diagnostics concern dynamic attributes, optional values or argument types. |
| Semgrep | Skipped. The executable was not on PATH. |
| Gitleaks | Skipped. The executable was not found. The new hook configuration passed local validation. |
| OSV-Scanner 2.8.0 | The original unpinned manifest produced six entries without auditable versions. The rerun included and verified all six installed versions and returned zero advisories. |
| Hypothesis 6.177.1 | Three properties passed in the work-copy Python, with up to 80 generated cases per property. They cover Arabic normalization, synthetic key redaction, and lecture numbers in unusual filenames. |

The remaining high Bandit findings are legacy SHA-1 identifiers for offline manual filenames, MCP tool names and lesson cache keys. Those values serve as labels. Changing them would invalidate existing labels or caches. Several medium findings flag standard-library XML calls, fixed service URLs, and intentional listener settings. The report-import change adds a guard before its XML parser, so Bandit still counts the parser itself.

Ruff counts were 62 chained statements, 30 late imports, 30 unused imports, 11 statements on a single line, eight assigned lambdas, five multi-import lines, five unused local variables, four ambiguous variable names and three formatted strings without substitutions. These were left as they were. Pyright continues to report the existing baseline so a later cleanup can work from actual diagnostics.

The committed requirements specify package names. Both dependency checks used a temporary file made from the six installed versions to avoid installing or resolving packages or treating missing versions as a clean result. Coverage is limited to those six versions. Neither scanner modified dependencies. The pre-commit configuration was validated locally and the Git hook was left for Ahmed to enable. [pip-audit options](https://github.com/pypa/pip-audit) · [OSV-Scanner lockfile support](https://google.github.io/osv-scanner/supported-languages-and-lockfiles/)
