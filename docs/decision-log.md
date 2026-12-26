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
