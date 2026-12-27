# AI-Assisted Disaster Relief Coordination and Resource Allocation Platform

A final-year engineering project for coordinating emergency reporting, relief operations, volunteers, and resources in disaster-response scenarios. The system is designed for Kerala, India, and treats AI output as a recommendation that requires authorized human review.

## Current implementation status

The platform supports public written and voice-only reporting, private tracking, priority and duplicate review, volunteer dispatch, contributor inventory, coordinator-approved allocation, role-scoped maps, the authority dashboard, notifications and offline synchronization. The Kerala incident monitor supports verified incidents, audited human impact, donor pledges and authority-approved volunteer duties. See the [Phase 13 guide](docs/kerala-incidents.md) for the map, workflows, migration and VS Code commands. See the [verification report](docs/verification.md) for measured results and remaining limitations.

## Prerequisites

- Python 3.11 or newer. The reviewed environment uses Python 3.14.4. On Python 3.11 train the optional model locally with the compatible scikit-learn version.
- Git
- PostgreSQL 15 or newer when moving beyond local SQLite development

## Local installation

From the project directory, create and activate a virtual environment.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, run the application using `.\.venv\Scripts\python.exe` instead of activating the environment.

For a new installation, copy the environment template once. On an existing checkout, keep your current configuration.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Generate a private value for `SECRET_KEY` with `python -c "import secrets; print(secrets.token_urlsafe(48))"` and save it in `.env`. Never commit `.env`.

## Running locally

Apply the existing migration before starting the app:

```powershell
flask --app run.py db upgrade
```

```powershell
python run.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The verified Kerala incident map opens immediately. Guests can choose **Register an emergency**, **Send a voice-only report**, or **Offline reports**. Signed-in users opening the same address see their role dashboard.

The [Phase 14 test summary](docs/testing/TEST_SUMMARY.md) links to the acceptance register, database and browser runs, measured capacity, outstanding findings and reproduction instructions.

## Reporting and reviewing requests

Anyone can choose **Register an emergency** on the homepage and either fill out the written form or send a voice-only report. The written form collects contact information, location, counts and assistance quantities. A voice-only submission requires just the recording. After submission, bookmark the private receipt link. It shows the request ID, submission time and current status. Keep a persistent `SECRET_KEY` so bookmarked receipts continue to work across restarts.

Signed-in volunteers can still submit reports on behalf of another person and reopen those reports under **View requests**. Authorities and administrators have access to the full review queue. Public reporting creates a report and an intake history entry without creating or linking a user account.

Optional single-frame JPEG and PNG photos up to 12 megapixels are decoded and saved as JPEGs in the private upload folder. The configured HTTP body limit applies to the entire submission (5 MiB by default). Use a private, persistent directory for uploads when deploying.

## Configuration

Configuration is defined in `app/config.py` and loaded from `.env`. Local development uses SQLite by default. To use PostgreSQL later, set `DATABASE_URL` in `.env`, for example:

```text
DATABASE_URL=postgresql+psycopg://username:password@localhost:5432/disaster_relief
```

The project supports `development`, `testing`, and `production` configurations. Production deployments must provide a secure `SECRET_KEY`, PostgreSQL URL, HTTPS, and environment-managed secrets.

Volunteers, NGOs and donors can register accounts. Government authority and administrator accounts are provisioned through the local CLI. Existing affected-person accounts remain in the historical records and cannot sign in.

```powershell
flask --app run.py create-authority
# Add --admin for an administrator account.
```

## Emergency priority recommendations

From the project root, run `python -m ml_training.train_priority` to reproduce the synthetic dataset, evaluation and Joblib pipeline. Set `PRIORITY_MODEL_ENABLED=true` in your local environment and restart the app. New submissions record a recommendation and its source. When inference is disabled or the artifact cannot be used, intake applies the documented fallback rules.

On the authority dashboard, open a recent request, choose a final priority and select **Save approved priority**. The original recommendation stays visible alongside the approved decision. Each decision records its reviewer and UTC timestamp. Requests submitted before this phase remain available for manual review.

The [model card](ml_training/README.md) covers the dataset search, feature schema, fallback rules, and limits of the synthetic evaluation.

## Reviewing possible duplicates

Each new emergency request with a text description is screened against active reports submitted within 72 hours. In **Authority Dashboard → Review possible duplicates**, compare the households and assistance needs. **Confirm and delete newer report** permanently removes the newer request, its files and all its assignments from volunteer inboxes. The earlier report and review decision remain available. **Dismiss match** keeps both reports. The Confirmed tab also supports deleting a previously confirmed duplicate and retrying interrupted attachment cleanup.

## Voice messages

For a report entirely by voice, open **Send a voice-only report**. Choose **Record and send voice report**, allow microphone access and speak. The recording sends automatically after 60 seconds. **Stop and send now** sends it sooner, and **Cancel recording** discards it before sending. A 16-bit PCM WAV file can also be attached and submitted. Use localhost or HTTPS for microphone access.

Voice-only reports appear immediately in the authority queue. An authority can listen, select the assistance heard and choose **Save needs and match volunteers**. This runs the normal matching workflow while the request is still submitted. Unspecified details remain unknown. Automatic priority prediction and text-based duplicate screening require structured data and written descriptions, respectively.

The written form supports a voice attachment to replace the two narrative fields. On that form, the reporter can stop, preview and submit. Authorities and active assigned volunteers can play the recording from the private request details. The signed receipt displays tracking updates and the verification decision.

The match score combines TF-IDF text similarity with location, time and contact evidence. Where both reports have coordinates, the prototype considers pairs within 3 km. Where distance is unknown, it requires a matching contact or a matching landmark within the same district. The score is a heuristic for review. Independently reported needs can have similar wording, and paraphrases or translations can be missed. See the Phase 5 entry in [the decision log](docs/decision-log.md).

## Volunteer coordination

1. Sign in as a **Volunteer** and open **Volunteer profile & availability**. Select the categories you are willing to support and the skills you have. For example, to receive rescue offers, select both **Rescue** and **Rescue support**. Enter your location, equipment and workload limit, mark yourself available and save the profile.
2. Check any combination of skills, equipment and assistance categories. Enter additional service skills one per line. Authorities can see those details. Automatic matching uses the listed category and skill pairs.
3. An authority opens **Volunteer matching and assignments**, checks the ranked candidates and approves an assignment. Rescue work also requires a checked training reference. The approved assignment reserves capacity and the volunteer can accept, decline or report progress.
4. For incident-wide duties, open a verified incident, review the requirements and express interest. The authority approves duties against the staffing target. The role dashboard links to incident duties and contribution history.

The default weights are distance 30%, skills 30%, availability 20%, equipment 10%, and workload 10%. To change them, use the five `MATCH_WEIGHT_*` settings in `.env.example`, keeping their sum at 100, then restart the app. Distance uses the Haversine formula. It contributes full points at the request location, falls to zero at 50 km, and contributes zero for unknown coordinates. Eligibility requires an available volunteer with spare capacity and a relevant skill in at least one assistance category they have selected.

## Resource management and allocation

1. Sign in as an NGO or donor. Open **Resource inventory → Register stock**. Choose the category, enter the total quantity and storage location, and set the low-stock threshold in the displayed unit. Coordinates are optional. Each contributor sees and edits their own lots. Uncheck **Available for allocation** to pause a lot.
2. As an authority or administrator, open **Allocate resources** on the dashboard. Requests are ordered by human-approved priority, then by recommended priority when approval is pending. Older requests come first within a priority. Opening **Resource needs and allocations** from a request reaches the same workspace.
3. Food and water quantities carry over from intake in meals and litres. Use **Add or revise a resource need** for other categories or voice reports. Enter the total required, including any amount already allocated. Medicines use packs, clothes use pieces, blankets use individual blankets, rescue equipment uses items, temporary shelter materials use kits, and transportation uses trips. Specify the exact product and pack size, clothing size, kit or vehicle when prompted.
4. Review the eligible lots. Suggestions prefer the lot that covers the largest share of outstanding demand, then the shortest known straight-line distance. Same-district stock ranks first among otherwise equal candidates without coordinates. Choose a quantity and click **Confirm allocation**. Stock and outstanding demand change together. Another lot can supply a shortfall.
5. **Allocation history** shows the request and lot IDs, coordinator, quantity, time and remaining balance. When an authority deletes a duplicate report, its confirmed commitments return to available stock with a release entry. Fulfilled deliveries remain consumed.

For a quick check, register **10 meals** with a low-stock threshold of **4** and open a request needing **9 meals**. Confirm **6**. The inventory should show **4 available**, **6 allocated** and **Low Stock**. The request should show **3 outstanding**.

## Location-based coordination

Sign in and choose **Coordination map** on the dashboard. Authorities and admins see permitted operations across Kerala. Volunteers see their own location and requests they submitted or can currently access through an assignment. NGOs and donors see their own centres with available stock. Public receipts contain no coordinates.

Filter by district and layer. Request priority and status apply to emergencies. Resource type applies to stocked centres. The initial view includes open requests. Red exclamation markers identify open critical reports. Authorities see the approved priority when available and the recommendation otherwise. Volunteers see approved priority only. The district table includes reports without coordinates and shows how many can be mapped.

From **Volunteer matching and assignments**, choose **View volunteer matching map** to see the ranked candidates for that request. Scores and Haversine distances come from the existing matcher. A candidate with missing coordinates remains in the ranked list if eligible.

Use **Use my current location** on a written report, volunteer profile or stock form. A voice-only report also has an optional location panel. Allow browser location access on localhost or HTTPS, or enter coordinates manually. Device coordinates are saved only when the form is submitted. When reporting for someone else or registering stock elsewhere, use that site's coordinates.

The project serves Leaflet 1.9.4 locally and loads the visible basemap tiles from OpenStreetMap. The location list and district table work without tiles or JavaScript. The tile service receives viewport tile requests and the app's origin. Marker records are rendered locally in the browser. [OpenStreetMap tile usage policy](https://operations.osmfoundation.org/policies/tiles/).

## Authority dashboard

Sign in as an authority or administrator and open **Dashboard**. District, priority and status filters apply to emergency counts, charts, map markers, operational queues and recent activity. Reports with missing coordinates still count. The priority chart uses the approved decision when present, then the recommendation, and groups reports with neither under **Unassigned**.

- **Pending verification** includes submitted, priority-assigned and under-verification reports. **Verified** counts requests currently at that stage. Open a queue to act on an individual request or duplicate pair.
- **Available volunteers** have an active account, have marked themselves available and have spare workload capacity across all districts. **Assigned volunteers** counts distinct people on matching requests. **Active assignments** counts approved, accepted and in-progress assignments.
- **Available and low-stock lots** use the storage district. **Allocated stock lots** counts distinct lots with confirmed or fulfilled allocations on matching requests. A request awaits allocation while it has an outstanding quantity in inventory units. Each **resource shortage** is a category and item specification whose combined outstanding demand exceeds compatible available stock across districts. The dashboard shows the deficit in that item's unit.
- **Recent activity** shows the latest ten recorded submissions, status changes, priority approvals, volunteer assignment events and stock movements for matching requests, in UTC.

Chart.js and Leaflet are served locally. The map background uses OpenStreetMap. This phase requires no additional Python packages or database migration.

## Verification, tracking and notifications

1. Open a request from the authority dashboard and select **Mark Under Verification**. Enter a reason suitable for the affected person and choose **Approve request** or **Reject request**. An authority can review the recommended priority separately.
2. A verified request advances to **Volunteer/resource assigned** when it has a dispatched volunteer or confirmed resources. If work started before verification, approval records the assigned stage and then the in-progress stage. Volunteers accept and update tasks in **My assignments**. For resource-only work, an authority marks the request **In Progress** and then **Completed**. Active volunteer tasks must be resolved before completion.
3. Rejection closes the request, cancels active tasks and restores confirmed stock in the same transaction. Delivered quantities remain in the allocation history. The audit records who made the decision, when, and why.
4. Guests can bookmark the signed receipt returned at submission. For a report filed on someone's behalf, the submitter or an authority can give the affected person the **Private tracking link** from request details. Anyone holding that link can read the stages, timestamps, approved priority and verification decision reason.
5. Signed-in users can open **Notifications**, filter unread messages and mark individual messages as read. Reviewers receive intake and operational updates. Volunteers receive assignment and permitted request updates. Contributors receive allocation updates concerning their own stock.

Volunteer synchronization failures can appear in **Notifications** once the server is reachable. The local report also displays its delivery status.

## Offline reporting

Run `python -m flask --app run.py db upgrade` before starting the updated app. While connected, open **Offline reports** from the homepage or volunteer dashboard on HTTPS or localhost. Wait for **Offline forms are ready on this device**. You can install ReliefCoord from a supporting browser or keep using the page.

1. Disconnect, then open the written or voice-only form. Submit the report and check that **Saved locally** appears beside its device-generated identifier. Reloading the page preserves pending details, photos and recordings in IndexedDB.
2. Restore connectivity and keep or reopen the app. It retries automatically. **Retry synchronization** requests another attempt. Some browsers can also synchronize in the background. Account reports synchronize only under the original reporting account; guest reports synchronize while signed out.
3. **Received by server** and **Open server record** appear after acknowledgement. At that point the browser replaces the queued form and attachments with the receipt. If validation fails, use **Correct report** to edit the saved entry. A missing acknowledgement can be retried using the same identifier.

Use a private browser profile and keep its site data until delivery is confirmed. Guest receipts stored in that profile are accessible to someone using it. A prepared device can collect reports during an outage. Central review, matching, dispatch and tracking require connectivity to the Flask server. Browser or device storage loss can remove local-only reports.

The optional browser regression test uses Node.js 22 or newer, a local Chrome installation and the project's Python environment. From the project root run `node tests/browser/offline.mjs`. Set `CHROME_BIN` or `TEST_PYTHON` if your executable locations differ. The check uses a temporary profile and SQLite database.

## Verification commands

```powershell
python -m compileall app run.py wsgi.py
python -m pytest
```

## Project documentation

| Document | Contents |
| --- | --- |
| [System architecture](docs/architecture.md) | Stack, roles, modules, algorithms, data flow and HTTP route inventory |
| [Project tree](docs/project-tree.md) | Complete repository layout and runtime storage |
| [Database schema](docs/schema.md) | Tables, relationships, columns, indexes and constraints |
| [Priority model card](ml_training/README.md) | Training, synthetic dataset, metrics, confusion matrix and limitations |
| [Verification report](docs/verification.md) | Workflow coverage, results, reproduction commands and known issues |
| [Deployment and recovery](docs/deployment.md) | Production environment, Waitress, PostgreSQL, migrations and backups |
| [Project status](docs/project-status.md) and [decision log](docs/decision-log.md) | Phase history and implementation decisions |
