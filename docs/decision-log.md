# Technical decision log

## Phase 1

- Selected a Flask application factory and Blueprint-ready modular monolith.
- Targeted PostgreSQL for deployment and SQLite for local development/testing.
- Enabled Flask-SQLAlchemy, Flask-Migrate, Flask-Login, and CSRF protection at startup; their feature-level use begins in later phases.
- Registered an anonymous-only Flask-Login loader so Phase 1 templates render safely before the Phase 2 User model exists.

## Phase 2

- Public registration cannot assign authority or administrator roles; privileged accounts are provisioned through the local Flask CLI.
- Initial schema supports future workflows; the presence of a table does not mean its operational feature is implemented.
- PostgreSQL is the recommended database; SQLite was used for local migration and tests pending PostgreSQL availability.
- Kept model training separate from runtime Flask inference.

## Phase 3

- Store quantities by assistance category and preserve the existing boolean indicators for later model inputs. Separate trapped people from the demographic counts because the groups can overlap.
- A person may submit their own report. Volunteers and authorized personnel may report on behalf of others. Keep the reporter's account separate from the affected person's contact details.
- Keep a district and landmark mandatory and coordinates optional as a pair. Leave new count fields unknown on older records.
- Advance reports one step at a time. Update the status and append its history in one transaction, conditional on the previous status. The intake service provides the integration point for later advisory services.

## Phase 4

- Train offline on reproducible synthetic cases. Persist source identifiers for the development forest and fallback policy.
- Capture location accessibility directly at intake, defaulting to Unknown. Existing reports receive no retrospective prediction.
- Keep the recommendation immutable during review. Only authorities and admins set the final priority. Record every approval and correction independently of request lifecycle history.

## Phase 5

- Reuse the existing duplicate_flags table. Store one pending record per qualifying pair with a combined score, detector version, cosine similarity, elapsed hours, distance if known, and contact and landmark match indicators. Each pair accepts one authority decision. A conditional update prevents a stale review from overwriting that decision.
- Compare new submissions with active reports from the preceding 72 hours. Normalize Unicode, case and punctuation, then compute cosine similarity with character TF-IDF n-grams of lengths 3–5. This preserves Malayalam vowel marks and tolerates small spelling edits. The vectorizer fits the current comparison set, so scores across submissions can differ.
- Require text similarity of at least 0.40 and combined score of at least 0.61. The score weights text 65%, proximity 20%, recency 10%, and matching contact 5%. Distance and time contributions decrease linearly to zero at 3 km and 72 hours. When coordinates are missing, an exact normalized landmark in the same district supplies the proximity contribution. A matching contact can also allow comparison without a known distance. The thresholds are prototype assumptions pending labelled evaluation.
- Keep intake and flags in one transaction. SQLite serializes writers. The PostgreSQL path serializes concurrent intake scans with a transaction-scoped advisory lock under default READ COMMITTED isolation. Live PostgreSQL verification is pending. If the NLP dependency cannot be imported, intake continues and a screening error is logged.

## Phase 6

- Volunteers complete operational profiles after account registration. Taking a volunteer offline excludes them from new recommendations while preserving their existing commitments.
- Rank candidates for verified, assigned and in-progress requests. Available volunteers must cover at least one need through both a selected category and a matching skill. Calculate workload from approved, accepted and in-progress assignments. Recheck eligibility during approval and save the score and reasons with the decision.
- A request-volunteer pair has one decision record. Its events preserve approvals, declines, progress notes, cancellations and completion. An active assignment grants the volunteer access to its request. Once the assignment ends, ordinary ownership rules apply.
- Use Flask's test clients and explicit app contexts for database assertions. A pytest-flask autouse context previously shared Flask-Login's cached user between distinct client sessions. Project pytest settings disable that optional plugin even in older virtual environments.

### Revised dispatch and duplicate review

- Dispatch one offer on submission and record a system event. Verification remains a separate human decision. Retain explicit availability, skill, category and capacity checks. Count other accepted, in-progress and completed assignments for the same request, excluding cancelled and declined offers.
- Confirming a duplicate deletes the newer report, its media and assignments. Preserve the request codes and duplicate review decision. A failed file deletion remains retryable after the database commits.
- Keep voice intake separate from text screening. Record up to 60 seconds and validate PCM WAV samples server-side. Free-text skills are visible to coordinators; predefined skills and categories determine matching.

## Phase 7

- NGOs and donors own stock lots. Authorities and administrators can review all lots and confirm allocations. Each lot has a fixed unit and specification. Medicine packs must match the requested product specification. The coordinator supplies quantities for medical, rescue and shelter requests expressed in people or places.
- Prioritize requests by final priority when available, then recommended priority as a fallback. Within a request, rank compatible offers by outstanding demand covered, distance and district. An unknown distance stays unknown. A lot is low at or below its contributor-defined threshold, initially five units.
- Read recommendations without reserving inventory. Confirmation locks dispatch operations, checks the lot version and outstanding demand, then commits the allocation, stock balance and audit event in one transaction. An operation key makes a retried confirmation idempotent. Inventory edits preserve existing commitments and reject stale versions.
- The confirmed allocation is a commitment of stock. Duplicate deletion releases outstanding confirmed commitments in the same transaction and keeps the movement history by request code. Fulfilled allocations do not return to stock.

## Phase 8

- Apply role and ownership restrictions before rendering coordinates or district counts. Reuse request visibility and current volunteer matching rules. Exclude archived duplicates and restrict resource centres to available stock. Lots at the same named site, district and coordinates share one centre marker.
- District totals include reports without coordinates. A critical marker identifies a reported location, not a measured hazard boundary. Geolocation requires an explicit action and manual coordinates remain available.
- Serve the pinned Leaflet 1.9.4 distribution and BSD licence from `app/static/vendor/leaflet`. Browser tile requests use OpenStreetMap attribution and an origin-only referrer. No external geocoding, routing or tracking service is used.

## Phase 9

- Calculate dashboard measures on each authorized read. Use current request status for verification and completion totals, and count a pending duplicate pair once when either report matches the filters.
- Use the registered district for local capacity and the request district for operational activity. Count assignments separately from distinct assigned volunteers. Apply workload limits across districts.
- Compare recorded demand with inventory by category, specification and unit. Explicit quantities supersede intake quantities. Subtract confirmed or fulfilled allocations before comparing the balance with available stock.
- Serve Chart.js 4.4.9 locally, use the Phase 8 map marker format, and provide request totals as text alongside both charts.

## Phase 10

- Serialize lifecycle writes with dispatch and allocation. Keep early dispatch available and record each reached stage when verification catches up to work in the field. A verified request requires an actual volunteer or resource commitment to enter the assigned stage.
- Require a reporter-visible reason for each approval or rejection. Guest receipts show decision reasons and status timestamps. Staff identities, assignment notes, contacts and attachments stay in role-protected views.
- Write alerts in the transaction that records the operation. Recheck recipient identity, role, request access and stock ownership when displaying alerts. Volunteers retain their own assignment decisions after a cancellation.
- A failed synchronization can be reported by its authenticated volunteer once the server is reachable. Coalesce repeated unread alerts with the same cause. The offline client remains a Phase 11 deliverable.

## Phase 11

- Cache an allowlist of public intake assets and two blank form variants. Obtain fresh session and CSRF information during sync. Protected pages, uploaded files, signed receipts and map tiles are excluded from the service worker cache.
- Store files and fields transactionally before clearing a form. A local identifier stays with the record through delivery attempts. The browser retains unconfirmed payloads and compacts them to receipts only after a matching server acknowledgement.
- Bind the idempotency check to the submitting principal, form mode, validated fields and attachment contents. Store the acknowledgement and report in the same transaction as dispatch and notifications. Keep the key after report removal so a late retry cannot recreate a confirmed duplicate.
- Foreground retries work when the app is open or reopened. Browsers with Background Sync may also deliver while the page is closed. Actual delivery always requires a reachable server.

## Phase 12

- Enforce the production configuration in the WSGI entry point and serve it with Waitress behind an HTTPS reverse proxy. Keep a persistent secret, explicit database URL and private upload path. Exclude dynamic private responses from HTTP caches.
- Use dialect-aware Boolean defaults in the initial migration to support first-time PostgreSQL installation. Existing databases at the head keep the same schema version. Test the historical upgrade with populated SQLite rows.
- Use a temporary SQLite file or a randomly named PostgreSQL schema per database fixture. Run the same route and concurrency checks against both. Exercise the actual WSGI entry point in its own process.
- Keep pytest and coverage tooling outside runtime requirements. Pin the reviewed training version on Python 3.12+ and preserve the Python 3.11 local training path. Treat serialized models as trusted operator-supplied artifacts.

## Phase 13

- Use one nullable indexed incident key on requests. Public intake, sync receipts and legacy reports work before an authority links an incident.
- Require explicit coordinator approval for every new volunteer assignment. Use the same capacity calculation for request assignments and incident duties. Keep qualification evidence in the private review records.
- Track human impact using attributed snapshots. A reported estimate and verified figures display their source and date. Unknown counts stay nullable.
- Keep stock balances authoritative in the inventory module. Track pending pledges separately, debit only at approval, and record delivery as a separate transition. Linked-request approvals reuse the request allocation service.
- Bundle licensed district polygons locally. The server-rendered incident list works independently of district geometry, JavaScript and third-party tiles.
