# Architecture

ReliefCoord is a modular Flask application for Kerala relief operations. One web process can serve public intake, role-specific pages, authorized media and the offline synchronization API. PostgreSQL stores operational state. A separate private directory stores photos and recordings. Training runs as an operator command outside the web process.

The Python stack uses Flask, Flask-Login, Flask-WTF, Flask-SQLAlchemy, Flask-Migrate, Alembic and psycopg. Pillow processes images. Pandas, NumPy, scikit-learn and Joblib support training and inference. The browser uses HTML5, CSS, JavaScript, Bootstrap 5.3.9, Chart.js 4.4.9, Leaflet 1.9.4, OpenStreetMap tiles, browser geolocation, a service worker and IndexedDB. Waitress serves production HTTP behind the site's TLS proxy.

## Components and boundaries

| Component | Responsibility |
| --- | --- |
| `run.py`, `wsgi.py`, `app/__init__.py` | Local startup, production WSGI startup and shared factory. The factory binds extensions, eleven Blueprints, CLI commands and error handlers. |
| `app/config.py`, `extensions.py`, `cli.py`, `utils/` | Environment selection, database/session/CSRF integration, authority provisioning and logging. |
| `auth/`, `services/permissions.py` | Public registration for volunteers, NGOs and donors. Authorities and admins are provisioned through the CLI. Session loading rechecks role and active status. |
| `requests/` | Guest and on-behalf intake, private media, status transitions, priority approvals, duplicate decisions, signed tracking receipts and attachment cleanup. |
| `ml/`, `ml_training/`, `models_artifacts/` | Feature contract, inference, deterministic fallback, candidate screening, offline training and the synthetic evaluation. |
| `volunteers/` | Skills, equipment, availability, capacity, ranking, dispatch offers, acceptance counts and progress events. |
| `resources/` | Contributor-owned stock, item-specific demand, recommendations, stock confirmation and movement history. |
| `location/`, `services/geo.py` | Role-filtered markers, district summaries and shared Haversine distances. |
| `dashboard/` | Role dashboards. The authority overview aggregates requests, priorities, staffing, stock, queues and recent activity using database queries. |
| `routes/`, `services/notifications.py` | Public homepage, error pages, recipient-scoped notifications, service worker, offline shell, session check and submission acknowledgements. |
| `models/`, `migrations/` | Relational mappings and versioned Alembic upgrades. |
| `templates/`, `static/` | HTML and forms rendered with Jinja2 and Bootstrap. Local JavaScript handles recording, geolocation, Leaflet, Chart.js, the service worker and IndexedDB. |
| `tests/unit/`, `tests/integration/`, `tests/browser/` | Deterministic scoring, HTTP and database workflows, production startup and browser acceptance. |

## Submission and decision flow

1. A guest submits a written or voice-only report. A volunteer can submit on another person's behalf. Flask validates the form and media, assigns a request identifier and records the initial history.
2. A structured report receives an advisory priority. A description can produce duplicate flags. Matching ranks compatible volunteers. An authority can approve an offer before request verification. A voice-only report enters review immediately. An authority can listen and specify the needs that initiate matching.
3. An authority or administrator approves or rejects the request with a reason, can approve a different priority, verifies assignments and confirms resource allocations. Volunteers accept or decline and record progress. An authorized confirmation removes a newer duplicate, releases outstanding stock and removes its assignments. The review decision and stock audit survive.
4. The signed receipt exposes tracking stages, approved priority and the decision reason. The receipt is a bearer link. Private contacts, recordings and precise coordinates require permission to view the report. Contributors can see their own stock, allocations and notifications. Affected people use the receipt without a login.
5. During an outage the prepared browser saves a UUID, fields and attachments in IndexedDB. On reconnection it obtains a fresh session/CSRF token and posts to `/offline/submissions`. A database receipt binds the UUID to the principal and payload. An identical retry receives the original acknowledgement. A retired UUID cannot recreate a deleted report. The browser keeps unacknowledged data and offers manual retry.

## Phase 13 incident monitoring

The incidents Blueprint serves a role-scoped map, JSON refresh feed, incident detail pages, assessments, contribution pledges and staffing duties. All signed-in dashboards embed the same monitor. Guests can browse verified incidents and track their own reports by private receipt. The authority dashboard retains the existing request-level charts and workflows.

An indexed nullable foreign key links each emergency request to at most one incident. A shared incident does not imply duplicate households. Incident impact comes from dated, authority-entered cumulative snapshots. Operational measures aggregate requests, resource needs, allocations and assignments separately. See the [incident workflow and boundary attribution](kerala-incidents.md) and [database schema](schema.md).

## Algorithms

| Decision | Implemented method | Human action |
| --- | --- | --- |
| Priority | One-hot categoricals and numeric counts/flags feed a 160-tree Random Forest. Missing, disabled or incompatible artifacts invoke ordered rules. The label, source and model version accompany the recommendation. | Reviewer records the final priority separately. Voice-only reports with unknown inputs require review. |
| Possible duplicate | Within 72 hours, compare normalized Unicode character 3–5 gram TF-IDF vectors by cosine similarity. Require text similarity ≥0.40. Compare within 3 km when both coordinates exist, otherwise require matching contact or district and landmark. Composite threshold 0.61 with weights 65% text, 20% proximity, 10% recency and 5% contact. | Compare people, needs and evidence before confirming deletion or dismissing the pair. |
| Volunteer matching | Rank available, compatible volunteers using distance, skills, equipment and remaining workload. Request and incident duties share capacity. | An authority approves each offer. Rescue assignments require a qualification check. Volunteers accept or decline. |
| Stock allocation | Order requests by approved or suggested priority. Calculate outstanding demand after commitments, filter compatible offered lots, rank by coverage and measured distance, then same district when distance is unknown. | A coordinator confirms quantity. The transaction rechecks demand and stock, updates inventory and records the movement once. |
| Map and statistics | Haversine estimates straight-line distance. Authorization and filters apply before serializing markers. Unlocated requests remain in district counts. | Users can supply coordinates manually. The dashboard exposes the underlying lists for follow-up. |

## Interfaces and data

Forms use same-origin GET and CSRF-protected POST with redirects after successful writes. Jinja embeds role-filtered data for Chart.js and Leaflet. Browser geolocation and microphone capture request device permission. The PWA exchanges multipart submissions and JSON acknowledgements. Medical details and guest receipt links belong in private storage and access-controlled views.

See the [project tree](project-tree.md), [database schema](schema.md), [model card and confusion matrix](../ml_training/README.md), [deployment guide](deployment.md) and [verification report](verification.md).

## HTTP routes

| Methods | Path | Handler |
| --- | --- | --- |
| GET | `/` | `main.home` |
| GET, POST | `/auth/login` | `auth.login` |
| POST | `/auth/logout` | `auth.logout` |
| GET, POST | `/auth/register` | `auth.register` |
| GET | `/authority/duplicates/` | `duplicates.queue` |
| POST | `/authority/duplicates/<int:flag_id>/remove` | `duplicates.remove_previous` |
| POST | `/authority/duplicates/<int:flag_id>/review` | `duplicates.review` |
| GET | `/dashboard/` | `dashboard.index` |
| GET | `/dashboard/affected-person` | `dashboard.affected_person` |
| GET | `/dashboard/authority` | `dashboard.authority` |
| GET | `/dashboard/donor` | `dashboard.donor` |
| GET | `/dashboard/ngo` | `dashboard.ngo` |
| GET | `/dashboard/volunteer` | `dashboard.volunteer` |
| GET | `/incidents/` | `incidents.monitor` |
| GET | `/incidents/<int:iid>` | `incidents.detail` |
| POST | `/incidents/<int:iid>/duties/<int:did>/<action>` | `incidents.duty` |
| GET, POST | `/incidents/<int:iid>/edit` | `incidents.edit` |
| GET, POST | `/incidents/<int:iid>/impact` | `incidents.impact` |
| POST | `/incidents/<int:iid>/needs/<int:nid>/interest` | `incidents.interest` |
| POST | `/incidents/<int:iid>/needs/<int:nid>/pledge` | `incidents.pledge` |
| GET, POST | `/incidents/<int:iid>/needs/<kind>` | `incidents.needs` |
| POST | `/incidents/<int:iid>/pledges/<int:pid>/<action>` | `incidents.review_pledge` |
| POST | `/incidents/<int:iid>/request-supplies/<code>/pledge` | `incidents.pledge` |
| POST | `/incidents/<int:iid>/requests` | `incidents.associate` |
| POST | `/incidents/<int:iid>/verify` | `incidents.verify` |
| GET | `/incidents/feed` | `incidents.feed` |
| GET | `/incidents/my-work` | `incidents.my_work` |
| GET, POST | `/incidents/new` | `incidents.edit` |
| GET | `/map/` | `location.overview` |
| GET | `/map/matches/<code>` | `location.matches` |
| GET | `/notifications/` | `notifications.inbox` |
| POST | `/notifications/<int:item_id>/read` | `notifications.mark_read` |
| POST | `/notifications/sync-failures` | `notifications.sync_failure` |
| GET | `/offline/` | `offline.shell` |
| GET | `/offline/session` | `offline.session_info` |
| POST | `/offline/submissions` | `offline.synchronize` |
| GET | `/requests/` | `requests.index` |
| GET | `/requests/<code>` | `requests.detail` |
| GET | `/requests/<code>/photo` | `requests.photo` |
| POST | `/requests/<code>/priority` | `requests.approve_priority` |
| POST | `/requests/<code>/status` | `requests.status` |
| GET | `/requests/<code>/voice` | `requests.voice` |
| POST | `/requests/<code>/voice-needs` | `requests.voice_needs` |
| GET, POST | `/requests/new` | `requests.new` |
| GET | `/requests/receipt/<token>` | `requests.receipt` |
| GET | `/resources/` | `resources.inventory` |
| GET, POST | `/resources/<code>/edit` | `resources.edit` |
| GET | `/resources/history` | `resources.history` |
| GET, POST | `/resources/new` | `resources.register` |
| GET | `/resources/queue` | `resources.queue` |
| GET | `/resources/requests/<code>` | `resources.allocate` |
| POST | `/resources/requests/<code>/allocations/<int:aid>/deliver` | `resources.deliver` |
| POST | `/resources/requests/<code>/confirm/<resource_code>` | `resources.approve` |
| POST | `/resources/requests/<code>/needs` | `resources.need` |
| GET | `/service-worker.js` | `offline.worker` |
| GET | `/static/<path:filename>` | `static` |
| GET | `/volunteers/assignments` | `volunteers.assignments` |
| POST | `/volunteers/assignments/<int:assignment_id>/<action>` | `volunteers.update` |
| GET | `/volunteers/matches/<code>` | `volunteers.matches` |
| POST | `/volunteers/matches/<code>/<int:volunteer_id>/<decision>` | `volunteers.decision` |
| GET, POST | `/volunteers/profile` | `volunteers.profile` |
