# Project status

## Completed

- Phase 0: architecture finalized.
- Phase 1: project foundation, configuration, logging, base homepage, setup documentation, and foundation tests.
- Phase 2: authentication, database models, role dashboards, and initial migration verified on SQLite.
- Phase 3: request intake, private photos, retrieval, authority review, and audited status changes verified on SQLite.
- Phase 4: synthetic training and evaluation, advisory inference, rule-based fallback, and audited human review verified locally.
- Phase 5: submission-time duplicate screening, private comparison queue, and recorded confirmation or dismissal verified on SQLite.
- Phase 6: volunteer profiles, configurable matching, authority approval, assignment responses, progress and cancellation verified on SQLite. The normal test suite passed all 47 tests, including cross-account access and CSRF checks. Migration `9bf8609f5b29` is applied locally.

## Pending

- Phase 2 verification: PostgreSQL integration remains to be checked with an available PostgreSQL server.
- Phase 7 (resource management and allocation) awaits instruction. Real-world priority evaluation and duplicate threshold calibration require labelled request data.

## Known issues

- PostgreSQL server availability has not been established; migration and integration tests have run against SQLite.
- NGO inventory and donor contribution workflows are pending.
