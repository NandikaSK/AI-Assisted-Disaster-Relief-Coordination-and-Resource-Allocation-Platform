# Phase 14 test plan

Baseline `f357e03` is retained on `checkpoint/phase14-baseline-f357e03`. Start with traceability, then verify the new opening page and regress the existing workflows. Test the public registration of an emergency without creating an affected-person login. Treat emergency requests, incidents, pledges, confirmed allocations and deliveries as distinct records.

| Requirement group | Test source and acceptance criteria |
|---|---|
| Entry, accounts, sessions, six role values | Factory, auth and permissions tests. The opening screen shows the incident board, guests can report, and private records require an authorized role. |
| Intake and review | Requests, tracking and incident tests. Written, volunteer-assisted and voice reports persist, invalid forms create no rows, reviews and receipts refer to the correct report. |
| Prediction and duplicates | Priority training, request integration and duplicate unit tests. Compare the feature contract and held-out labels, check model failure and human decisions. |
| Staffing and supplies | Volunteer, resource and incident tests. Confirm qualification, capacity, units, available balances, commitments, progress and audit records. Competing transactions must preserve these invariants. |
| Maps and dashboards | Location, dashboard, incident and browser tests. Public feeds omit private fields, 14 district shapes load, filters and fallback lists remain usable. |
| Offline and recovery | Offline, tracking, deployment and browser tests. Local reports survive navigation and network loss, repeated acknowledgements resolve to one server record. |
| System characteristics | Disposable database migration and concurrent writes, controlled loopback load, local dependency checks, accessibility and browser checks. Record environment-dependent gaps separately. |

Use pytest temporary databases and uploads. PostgreSQL must be a newly initialized local test cluster or a dedicated test database. The browser uses a temporary profile. Load tests create their own loopback server and fictional records. Keep runtime credentials, personal records and tracking links out of saved evidence. Report each logical test once even when executed on multiple backends. Save measurements separately from pass criteria. Operational reliability requires independent field data and deployment testing.

## Workflow acceptance

| Workflow | Principal checks | Evidence |
|---|---|---|
| A. Rescue | Guest registers a written emergency. Staff see the recommendation, verify, link to an incident and approve a qualified worker. The worker accepts, starts and finishes. Authority completes the request. Guest receipt, incident and notifications reflect the outcome. | `test_incident_rescue_workflow.py` and `test_requests.py` |
| B. Donation | A contributor pledges from registered stock. A coordinator confirms against outstanding demand. Delivery changes the fulfilment state exactly once. Wrong-owner and repeated submissions are checked. | `test_incidents.py` and `test_resources.py` |
| C. Offline report | Prepared guest browser loses server access. A quota failure retains the file. Successful save survives closing the tab. Reconnection and manual retry return one receipt. A separate replay check kills and reopens the whole test server. | Browser logs, `test_offline.py` and `restart.json` |
| D. Similar household reports | Review candidates, independently retain and link reports, explicitly confirm or dismiss flags, and verify stock/assignment consequences of human confirmation. Assessments use authority-entered cumulative counts. | `test_duplicate_detection.py`, `test_incidents.py`, `test_requests.py`, and synthetic pair diagnostics |

The suite uses unit, integration, functional, system, end-to-end and regression tests. Input partitions include missing, empty, malformed, maximum, signed, fractional, nonfinite, Unicode and repeated values where relevant to the field. Test forms require HTTP string values, including the string zero. Two new fixture assertions initially failed because Python numeric zeros were passed directly to WTForms. A corrected HTTP-equivalent fixture passed in the final runs. Recovery tests interrupt stock, assignment and notification writes and verify state through a subsequent transaction. Concurrency tests synchronize independent clients with a barrier. The load stages are short read bursts. Browser automation samples keyboard access, text contrast, responsive layout and fallback behavior. Manual acceptance criteria are in [Known limitations](KNOWN_LIMITATIONS.md).

## Reproduction

Use the project virtual environment and the repository root. Every runner below creates disposable data. For PostgreSQL set `PG_BIN` to a directory containing `initdb` and `pg_ctl`. The test run used PostgreSQL 16.2. Run the cluster command under a non-superuser OS account.

```powershell
python -m pytest -q --cov=app --cov-report=json:docs/testing/results/coverage.json --junitxml=docs/testing/results/sqlite.xml
python -m tests.qa.postgres -q --junitxml=docs/testing/results/postgres.xml
node tests/browser/offline.mjs
node tests/browser/firefox.mjs
python -m tests.qa.restart
python -m tests.qa.evaluate
python -m tests.qa.load
python -m tests.qa.load --connections 400
python -m tests.qa.operations
python -m tests.qa.inventory
python -m tests.qa.register
```

The browser harness uses Node's built-in browser protocol APIs. Set `CHROME_BIN` to Edge to rerun the Chromium workflow there. Set `FIREFOX_BIN` or `TEST_PYTHON` when executables are outside the documented defaults. Capture browser success messages in the corresponding results file and omit private receipt URLs from server logs. The register combines both JUnit files, browser logs and measurement JSON files. Pytest and pytest-cov are in the project's development requirements. Bandit and pip-audit are optional QA-only installations. See the [security report](SECURITY_REPORT.md) for versions and scan commands.
