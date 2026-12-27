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

Phase 9 adds the authority/admin dashboard with database-backed request, staffing and stock measures, item shortages, operational queues, Chart.js distributions, an emergency map and a chronological activity feed. It uses the existing schema and workflow routes.

Phase 9 verification passed all 70 tests on SQLite with one existing Flask-Login deprecation warning. The request and chart totals matched an independent read-only count of the development database. Chrome rendered both charts and opened the request marker popup at desktop and narrow window widths using isolated test records.

Phase 10 connects verification decisions, assignments, allocation and volunteer progress to the request history. Signed receipts provide tracking for guest and on-behalf submissions. Recipient-scoped notifications use the existing notifications table. No migration is required.

The full SQLite suite passed 73 tests with one existing Flask-Login deprecation warning. HTTP startup, protected inbox redirects, migration consistency and database foreign keys were checked locally. Integration tests covered early dispatch, resource-only completion, rejection and stock release, guest tracking, cross-account inbox isolation, CSRF, sync-failure reporting and rollback on notification failure.

Phase 11 adds installable PWA metadata, a cached public intake shell, an IndexedDB queue and idempotent synchronization for written and voice-only reports. Migration `b11000000001` records accepted client identifiers and preserves them after duplicate removal. Local development uses SQLite.

All 76 tests passed on SQLite, with one existing Flask-Login deprecation warning. Chrome saved written and voice reports while the test server was stopped, preserved the recording through an offline reload and synchronized after reconnection. Dropping a successful response left the written report pending; manual retry retrieved its original acknowledgement without adding another database row. The isolated browser test used rule-based priority prediction.

## Phase 12

The integration review exercised all 16 requested workflows. PostgreSQL accepted the full migration chain and Alembic's schema comparison. The historical SQLite upgrade check retained a legacy reporter, request and status event. Waitress served the production entry point over loopback. Chrome submitted offline reports and displayed the received data in the authority charts and map. The [verification report](verification.md) records the tested environment and suite results.

## Phase 13

Checkpoint `4ca48a3` preserves the pre-implementation plan. The incident monitor, role dashboards, audited assessments, request association, inventory-backed pledges and approved staffing duties are implemented. The [Phase 13 guide](kerala-incidents.md) covers the workflows, source licence and operator commands. The migration head is `d13000000001`. No new runtime package is required.

The complete suite passed 86 tests in each database configuration, SQLite and PostgreSQL. A separate Chrome run passed the map, mobile, offline and network-failure checks. A populated migration rehearsal preserved every original column value across the 16 existing application tables. See the [verification details](kerala-incidents.md#verification).

## Pending and known issues

Phase 14 made the Kerala monitor the opening page and added regression coverage for stale edits, rescue eligibility, delivery percentages, sign-in limits, database recovery and concurrent coordination. See the [Phase 14 acceptance report](testing/TEST_SUMMARY.md) for the current release gates.

Public HTTPS deployment, a backup restoration drill on the selected host, target-device checks and peak-load testing remain open. Priority evaluation on independently labelled emergencies and duplicate threshold calibration need real data. The [verification report](verification.md) also identifies the remaining dependency advisory and deprecation warning. The [deployment guide](deployment.md) covers host configuration, migration and recovery.
