# Phase 14 acceptance report

**The Kerala incident board opens at the site root.** Guests see verified incidents and can submit a written or voice report without signing in. Returning team members go directly to their own role dashboard. The existing incident URL continues to work.

## Final results

| Acceptance register | Count |
|---|---:|
| Designed cases | 160 |
| Executed cases | 152 |
| Passed | 145 |
| Failed | 7 |
| Blocked | 7 |
| Not Executed | 1 |

Each parameterized pytest case counts once across both database configurations. Browser suites count once per browser. Each measured burst and each deliberately skipped 1,000-client stage is a separate case for its database size and connection profile. The seven failures comprise six load gates and one dependency gate. The seven blocked cases comprise four larger bursts stopped by their preceding stage, independent field labels, physical accessibility/device acceptance, and the hosted security/recovery drill. A long-duration endurance trial was not executed. Initial experiments and diagnostic ML pairs are reported separately.

**117 pytest cases passed in each configuration** on December 28, 2026. The SQLite run covered 2,741 of 2,899 executable Python statements under `app` (**94.55%**). The coverage denominator excludes JavaScript, migrations and the training scripts. PostgreSQL tests migrated a disposable schema per fixture. SQLite also exercised a populated historical upgrade, referential checks and the Waitress entry point. Both runs reported one Flask-Login deprecation warning. [SQLite JUnit](results/sqlite.xml) · [PostgreSQL JUnit](results/postgres.xml) · [Coverage](results/coverage.json)

## Workflow and failure evidence

- **Rescue and review.** A fictional household submitted a Malayalam emergency, received a Critical recommendation, and tracked it through verification, association with an incident, qualified assignment, acceptance, progress and completion. Separate tests exercised private attachments, reviewer overrides and candidate duplicates.
- **Stock and staffing.** Concurrent PostgreSQL approvals for the final stock, remaining demand or a volunteer's last slot preserved limits. Competing status updates produced a single transition. Injected audit failures rolled back both decisions and stock or assignment changes. Retrying succeeded. Contributions, approved quantities and deliveries were checked against the actual records.
- **Offline.** Chrome and Edge retained the form after a simulated storage failure, recovered a saved recording after closing the tab offline, and synchronized through lost acknowledgement and manual retry. In a separate full process restart, replay returned HTTP 200 for the original request after HTTP 201 on creation. The database contained one report and one sync receipt. [Restart evidence](results/restart.json)
- **Browsers.** Chrome 159 and Edge 159 exercised the public landing map, 14 districts, role charts, marker selection, fallback lists, slow transfer, 390/768/1280-pixel layouts, keyboard focus and legend-text contrast. Firefox 132 independently opened the guest map and voice intake link. [Chrome](results/chrome.txt) · [Edge](results/edge.txt) · [Firefox](results/firefox.txt)
- **Structure.** The template check compiled 39 templates and resolved 51 distinct statically named endpoint references against the factory's route registry. The database inventory identifies 21 tables, 46 foreign keys and 50 check constraints on temporary SQLite. Python compilation, JavaScript syntax checks and installed package compatibility checks succeeded. [Inventory](results/inventory.json)
- **Model.** The synthetic holdout produced 589 correct classifications out of 590, including 203 of 203 Critical examples. Text matching missed a translation and flagged two separate fictional households with identical shelter wording. [ML evaluation](ML_EVALUATION_REPORT.md)

## Defects and release decision

Nine findings were registered. Seven corrections cover dashboard entry, stale incident edits, premature 100% fulfilment, mixed rescue eligibility, future reporting times, database-outage recovery and sign-in throttling. Two findings remain open: high-load capacity and the Pillow dependency advisory. Changes require no schema migration or new application dependency. The pre-change Git checkpoint is `checkpoint/phase14-baseline-f357e03`.

The functional regression gates passed. **Peak-capacity and deployment acceptance remain open.** The 400-connection test profile served 500 simultaneous dashboard requests at all three data sizes, but exceeded the five-second p95 target with 10,000 reports. At 1,000 clients it lost 402 requests in each attempted wave. No production or personal database was used in these tests.

[Case register](TEST_CASES.csv) · [Requirement traceability](TRACEABILITY_MATRIX.csv) · [Defect register](BUG_REPORT.csv) · [Security review](SECURITY_REPORT.md) · [Performance measurements](PERFORMANCE_REPORT.md) · [Remaining acceptance checks](KNOWN_LIMITATIONS.md) · [Plan and reproduction commands](TEST_PLAN.md)
