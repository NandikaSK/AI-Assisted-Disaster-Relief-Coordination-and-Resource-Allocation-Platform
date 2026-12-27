# Phase 12 verification

The integration tests create their own users, emergency reports, stock lots, assignments and notifications. They exercise the HTTP routes and inspect committed database records. No tests require a copy of affected-person data.

## Environment and observed results

Verification ran on Windows with Python 3.14.4, SQLite 3.50.4, PostgreSQL 16.2, Flask 3.1.3, scikit-learn 1.10.0 and Waitress 3.0.2. Browser acceptance used Chrome 159.0.8154.113 and Node.js 25.9.0. PostgreSQL ran on loopback in a disposable cluster. A separate read-only check of the local development database returned migration head `b11000000001`, SQLite quick-check result `ok` and zero foreign-key violations.

| Check | Observation |
| --- | --- |
| SQLite suite | 81 tests passed in 212.07 seconds. One Flask-Login deprecation warning appeared. |
| PostgreSQL suite | 81 tests passed in 294.89 seconds with the same Flask-Login warning. The concurrent stock, demand and synchronization tests used independent PostgreSQL connections. |
| Migrations | PostgreSQL applied all ten revisions from an empty database to `b11000000001`. Alembic reported no model drift. A populated SQLite database upgraded from the initial revision and retained its historical reporter, request and status relationship. SQLite foreign-key checks passed. |
| Production startup | Waitress served the homepage and manifest from the migrated SQLite database. The restricted dashboard redirected to sign-in. The login response carried production security headers and a secure session cookie despite a development environment selection for local startup. |
| Imports and frontend integration | Python compilation passed. All 56 application modules imported. All 33 Jinja templates compiled. Literal template endpoint references resolved against 45 URL rules and literal static file references existed. The application JavaScript, service worker and browser test passed Node syntax checks. |
| Browser | Desktop Chrome queued voice and written reports while the server was stopped, recovered the recording after reload and delivered both after reconnection. Dropping an acknowledgement and manually retrying left exactly two reports and two receipts. The reviewer opened a synchronized report marker and viewed both reports in the charts. |
| Model reproduction | Retraining in a temporary directory from the checked-in synthetic CSV reproduced the complete evaluation JSON, including the dataset hash, 590-case holdout and confusion matrix. Synthetic Critical recall was 203/203. |
| Dependencies | Offline installation checks resolved both dependency manifests with the installed packages. `pip check` reported no broken requirements. |

## Issues corrected during review

- The original migration assigned integer defaults to Boolean columns. It now emits type-correct defaults for PostgreSQL and SQLite.
- The production entry point could inherit local development settings. It now selects production explicitly, requires a persistent secret and explicit database URL, and supports the psycopg driver with common provider URL formats.
- Private deployment settings now cover remember-me cookies, dynamic response caching and refusal to place uploads beneath Flask's public static directory. Database errors roll back the transaction and return a generic retry response.
- Registration checks the trimmed name and actual phone digits. The privileged-account CLI handles a conflicting concurrent registration. The PostgreSQL test fixtures isolate uploads, migrations and concurrent writes from developer data.

## Coverage

| Requested workflow | What the tests check | Evidence in the repository |
| --- | --- | --- |
| 1. Registration and authentication | Password hashing, duplicate email, registration validation, sign-in, sign-out, CLI provisioning and CSRF | `test_auth.py` |
| 2. Role permissions | Role dashboards, unavailable affected-person login, session revalidation, forbidden access and isolation between users | `test_permissions.py`, `test_requests.py`, `test_tracking.py` |
| 3. Emergency submission | Public written and voice-only reporting, on-behalf reporting, coordinates and counts, validated private attachments, identifiers and rollback | `test_requests.py`, `test_tracking.py` |
| 4. Priority prediction | Train, save and reload the synthetic forest, submit via HTTP, inspect recommendation and override history, exercise disabled, missing and damaged artifacts | `test_requests.py` |
| 5. Duplicate detection | Similar and dissimilar descriptions, Unicode, distance, time, review decisions, newer-report deletion and cleanup | `test_duplicate_detection.py`, `test_requests.py`, `test_resources.py` |
| 6. Volunteer registration | Account and profile creation, multiple skills, assistance categories, equipment and availability | `test_auth.py`, `test_volunteers.py` |
| 7. Volunteer matching | Weighted ranking, capacity and compatibility, pre-verification offers, acceptance counts, cancellation and progress | `test_volunteer_matching.py`, `test_volunteers.py` |
| 8. Resource management | Contributor ownership, eight categories, units, editable inventory, available balances and low-stock limits | `test_resources.py` |
| 9. Resource allocation | Outstanding demand, recommendations, confirmation, repeat confirmation, concurrent competition for stock or demand and release audit | `test_resources.py` |
| 10. Mapping | Role-specific detail, district filters, missing coordinates, distance ranking and a real Leaflet popup | `test_location.py`, `tests/browser/offline.mjs` |
| 11. Authority dashboard | Recorded counts, charts, queues, district filters, activity and chart rendering after actual submissions | `test_authority_dashboard.py`, `tests/browser/offline.mjs` |
| 12. Verification | Valid transitions, approval/rejection reasons, resource-only completion and cancellation of early commitments | `test_tracking.py` |
| 13. Tracking | Guest and on-behalf receipts, restricted data, timestamps and responsible actors | `test_requests.py`, `test_tracking.py` |
| 14. Notifications | Correct recipients, unread/read, forbidden cross-account access, assignment, stock and sync-failure events | `test_tracking.py` |
| 15. Offline storage | Prepared public shell, offline voice and written submissions, recovery of the recording after offline reload | `test_offline.py`, `tests/browser/offline.mjs` |
| 16. Synchronization | Reconnect, manual retry, lost acknowledgement, simultaneous retries, payload conflicts, principal changes and retired keys | `test_offline.py`, `tests/browser/offline.mjs` |

## Reproduce the checks

Install `requirements.txt` in a virtual environment. Run each command from the project root.

```powershell
python -m compileall -q app migrations ml_training tests run.py wsgi.py
python -m pip check
python -m pytest -q
node tests/browser/offline.mjs
```

The default pytest backend is an isolated temporary SQLite file. To use PostgreSQL, set `RELIEF_TEST_POSTGRES_URL` to a **dedicated test database** using a `postgresql+psycopg://` URL in the terminal environment, then run `python -m pytest -q` in that terminal. The account needs permission to create schemas. Each database fixture migrates a new private schema and drops it at teardown. Pure unit tests need no database. The historical migration and Waitress smoke test uses its own disposable SQLite file in either mode. Use `Remove-Item Env:RELIEF_TEST_POSTGRES_URL` to return to local SQLite testing.

The browser check requires Chrome and Node.js 22 or later. It uses a temporary browser profile, local database and stoppable HTTP server. It inspects IndexedDB and the server row counts after disconnect, reconnect and retry. The chart and map check uses the same two submitted reports. Browser tests can use `CHROME_BIN` and `TEST_PYTHON` to select executables.

## Limits and follow-up

- The Random Forest's published evaluation uses synthetic labels. Operational accuracy, Critical recall in real disasters and duplicate thresholds still require independent labelled incidents. Voice-only intake depends on an authority listening and recording assistance needs.
- The browser run used desktop Chrome and supplied a WAV fixture. Device microphone behavior, other mobile browsers and accessibility with assistive hardware require field checks. Offline delivery requires an initialized browser, retained device storage and eventual access to the central server.
- Map pins and straight-line distance work without routing data. Basemap imagery requires the external tile service. The automated browser run blocks external hosts. Bootstrap uses an integrity-checked CDN on the online pages.
- Dispatch and confirmation serialize writes for correctness. Concurrency tests cover simultaneous requests for the final units of stock and simultaneous replay of one offline report. Peak emergency traffic, multi-instance failover and operational recovery times have not been measured.
- A Flask-Login remember-cookie test emits an upstream Python deprecation warning. The dependency review upgraded Pillow and the Python test/install tooling. The reviewed Pillow release still has an advisory involving `ImageMath`. The upload path uses the JPEG/PNG decoder and re-encoder and does not call that API. Track the upstream fix. [Pillow advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
- Public hosting, reverse proxy TLS, site-specific backup restoration and an independent security assessment remain deployment-site checks.
