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
