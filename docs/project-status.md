# Project status

## Completed

- Phase 0: architecture finalized.
- Phase 1: project foundation, configuration, logging, base homepage, setup documentation, and foundation tests.
- Phase 2: authentication, database models, role dashboards, and initial migration verified on SQLite.
- Phase 3: request intake, private photos, retrieval, authority review, and audited status changes verified on SQLite.
- Phase 4: synthetic training and evaluation, advisory inference, rule-based fallback, and audited human review verified locally.
- Phase 5: submission-time duplicate screening, private comparison queue, and recorded confirmation or dismissal verified on SQLite.
- Phase 6 includes multi-skill profiles, automatic dispatch at intake, subsequent authority review, volunteer responses and counts of other accepted volunteers. Emergency reports support private voice messages. Confirmed duplicates are deleted together with their assignments.
- Local verification covers SQLite migration `e62000000001`, attachment privacy, permanent duplicate removal and acceptance counts. A headless Chrome check recorded a simulated microphone, submitted a voice-only narrative and decoded its saved audio for playback.

Public emergency intake is available from the homepage. Volunteers, NGOs, donors, authorities and administrators can sign in. Guest receipts support status tracking and migration `f63000000001` preserves historical account references.

Voice-only intake is available from the homepage and the emergency form. Migration `a70100000001` allows unknown details for recorded reports while retaining the required fields for written reports. Authorities can listen and initiate volunteer matching.

Phase 7 adds NGO and donor inventory, eight resource categories, per-lot low-stock thresholds, request requirements, proximity-based recommendations, coordinator confirmation and allocation history. SQLite migration `f6545ba7ac7f` adds explicit needs and stock movement records.

Phase 8 adds role-scoped Leaflet maps, district statistics, critical request markers, matching maps and optional browser geolocation. It uses existing coordinate columns and requires no migration.

Phase 8 verification passed all 69 tests on SQLite. A Chrome check rendered live tiles and a critical request popup, exercised the tile failure message and checked location permission grant and denial with simulated coordinates. The suite reported one Flask-Login deprecation warning.

## Pending

- Phase 2 verification: PostgreSQL integration remains to be checked with an available PostgreSQL server.
- Phase 9 (authority dashboard and analytics) awaits instruction. Real-world priority evaluation and duplicate threshold calibration require labelled request data.

## Known issues

- PostgreSQL server availability has not been established; migration and integration tests have run against SQLite.
