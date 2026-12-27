# Kerala incident monitoring and relief coordination

## Access and publication

The Kerala incident map opens on every operational role dashboard. Guests can open **Verified Kerala incidents** from the homepage, register an emergency and retain their private receipt. Authorities and admins can see draft incidents, create or edit an incident, verify it for publication, and change its operational status to resolved. The incident's entered severity is independent of request-level ML priority recommendations. All overview fields, including source and area, are intended for public release on verification. Enter a public landmark or area rather than a residential address.

One incident can contain several independent household reports. Authorities use the request code from the existing review queue to link or unlink a report. The detail page exposes pending duplicate evidence for a linked report to reviewers. Linking a report does not change its verification or duplicate status. Existing reports, voice-only reports and offline submissions can remain unlinked.

Impact assessments store cumulative counts for the incident, including households, injuries, fatalities, missing people, rescue and shelter needs. An authority records a source and marks the snapshot reported or verified. A blank value means unknown and zero is a known count. Fatalities require a verified snapshot. The dashboard reads the latest assessment. A reviewer can inspect every prior snapshot and its author. Request counts, assigned volunteers and stock quantities are computed independently to avoid multiplying people or quantities across joins. Individual affected people are never counted by summing overlapping request populations.

## Supply and staffing workflows

1. Authorities record additional incident demand in inventory units and can link existing requests with their own needs. Additional demand means supplies **beyond** those already requested by the linked households. Item-specific requirements and lots use the same normalized specification, such as a pack size.
2. An NGO or donor registers a stock lot in **Resource inventory**. On the incident detail page they select the matching lot and enter a pledge. The token on the form makes a repeated submission idempotent. **Contribution history** shows the contributor's own records.
3. An authority approves or declines a pledge. Approval checks stock and outstanding demand under the allocation lock before debiting the lot. A linked-request pledge uses the existing request allocation service. Delivery is a separate authority confirmation. For request allocations, confirm physical receipt of the whole allocated lot. All associated pledges for that lot reflect this receipt. Rejection or confirmed duplicate removal releases undelivered request commitments.
4. Required, pledged, allocated-awaiting-delivery and delivered quantities have distinct meanings. Remaining to allocate is required minus allocated and delivered, floored at zero. Delivery percentage uses delivered divided by required. The inventory unit is shown alongside each row. History distinguishes additional incident commitments from request allocations.
5. An authority sets staffing targets by category. A volunteer with the required skill, availability and spare capacity can express interest. Their interest does not reserve a position. Authorities review matching candidates and approve duties. Rescue and medical roles require a checked qualification reference. Volunteers accept, decline, start or finish through **My incident duties**. Incident and request assignments share workload limits. Availability counts indicate people with a matching profile and spare capacity. They do not certify a professional qualification.
6. Request matching continues to rank candidates using the existing weights. All new assignments require an explicit authority approval. Legacy offers can be reviewed from the matching page. Linking requests, saving profiles, confirming duplicates and synchronizing reports cannot dispatch a new volunteer automatically.

## Map and data source

District selection, location/name search and severity, type, status, supply and staffing filters apply to both the marker layer and the incident list. Nearby markers are clustered by projected screen position at the current zoom. A cluster opens a list of its incidents, including co-located reports. Unlocated incidents remain available in the list. General users see incident coordinates rounded to two decimal places. Request coordinates, reporter identities, voice attachments and contacts are outside the incident feed.

The dashboard checks the database feed every 60 seconds while visible. A failed refresh keeps the last received information. The list is rendered on the server and remains available when JavaScript, boundaries or basemap tiles cannot load. Maps and charts use the project's vendored Leaflet and Chart.js. No additional mapping service or geocoding key is required.

The local district GeoJSON is a derivative of OpenDataKerala's June 2021 OpenStreetMap snapshot, revision `7f9c841f0c12b61aaa23fa827a84eb03a39e1637`. It retains the 14 named district polygons and multipolygons, including islands and interior rings. It drops unrelated features and tags, normalizes district names, and rounds geographic coordinates to five decimal places. The derived database is distributed under ODbL 1.0, © OpenStreetMap contributors. It provides geographic context, not a live administrative or operational boundary service. [Dataset](https://opendatakerala.org/datasets/kl-district/) · [Pinned source](https://github.com/opendatakerala/kl_district/blob/7f9c841f0c12b61aaa23fa827a84eb03a39e1637/Kerala_districts.geojson) · [Licence](https://opendatacommons.org/licenses/odbl/1-0/)

## Running the update in VS Code

From the repository root in PowerShell, use the project's virtual environment. Back up the database and uploads before applying a production migration. Run each command separately.

```powershell
.\.venv\Scripts\python.exe -m flask --app run.py db upgrade
```

```powershell
.\.venv\Scripts\python.exe -m flask --app run.py db check
```

```powershell
.\.venv\Scripts\python.exe run.py
```

Open the local homepage and choose **Verified Kerala incidents**. A new database starts with an empty incident list. Sign in as an authority and create and verify a record to populate it. Use the existing tracking and allocation pages for private case details.

## Implementation and limitations

| Files | Change |
| --- | --- |
| `app/models/incident.py` and the Phase 13 Alembic revision | Five incident tables, optional request association and extended inventory categories. |
| `app/incidents/` | Role-filtered map data, attributed assessments, request association, supply and staffing summaries, contribution and duty transitions. |
| `app/templates/incidents/`, `app/static/js/incidents.js`, `app/static/css/incidents.css` and `app/static/data/` | Dashboard, map interactions, list fallback, responsive views and licensed district geometry. |
| Existing dashboard, volunteer, request, resource and notification modules | Embed the monitor, enforce human approval, share capacity and stock transactions, and expose role-specific work history. |
| `tests/integration/test_incidents.py` and `tests/browser/` | Database-backed role and workflow checks, real Chrome rendering and offline/network fallback. |

Search covers stored incidents, localities and district names. Qualification checks rely on the approving authority's review of credentials. The staffing panel measures active coverage of incident-wide positions. Household requests retain their separate assignment workflow. Population totals depend on an authority reconciling people across reports. The map is periodically refreshed and external basemap tiles need connectivity. Peak-load capacity, operational field use and physical-device accessibility remain unverified.

## Verification

| Check | Observed result |
| --- | --- |
| Full SQLite suite | 86 passed, including registration, private receipts, duplicate review, priority recommendations, inventory concurrency, offline replay and the new incident workflows. |
| Full PostgreSQL suite | 86 passed on a disposable PostgreSQL 16.2 instance. A fresh installation migrated to `d13000000001` and Alembic reported no model drift. |
| Final dashboard and permission checks | All 13 selected integration tests passed after updating the activity panel and notification links. |
| Mobile and network fallback | Headless Chrome rendered all 14 district paths at 390 CSS pixels wide, clustered co-located markers, filtered the list and opened the selected incident. The server-rendered list worked with map assets blocked. The same run passed the offline intake and replay checks. |
| Local migration rehearsal | Compared every existing column value in all 16 original application tables before and after upgrading a copy. All comparisons matched. The upgraded copy and the backed-up local development database both passed foreign-key checks. |
| Route and dependency checks | All 38 Jinja templates compiled. Literal endpoint references and local documentation links resolved. Python compilation, JavaScript syntax checks and `pip check` passed. |

The Flask-Login remember-cookie test continues to emit its upstream Python deprecation warning. Test records were created only in disposable databases. The existing development database contained zero verified incidents after migration.
