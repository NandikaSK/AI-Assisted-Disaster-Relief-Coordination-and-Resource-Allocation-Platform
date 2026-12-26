# AI-Assisted Disaster Relief Coordination and Resource Allocation Platform

A final-year engineering project for coordinating emergency reporting, relief operations, volunteers, and resources in disaster-response scenarios. The system is designed for Kerala, India, and treats AI output as a recommendation that requires authorized human review.

## Current implementation status

The platform supports account registration, emergency reporting and tracking, priority and duplicate review, volunteer profiles, matching, and assignments. Local verification uses SQLite. Live PostgreSQL verification is outstanding.

## Prerequisites

- Python 3.11 or newer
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

Copy the example environment file and set a unique local secret:

```powershell
Copy-Item .env.example .env
```

Replace `SECRET_KEY` in `.env` with a long, random value. Never commit `.env`.

## Running locally

Apply the existing migration before starting the app:

```powershell
flask --app run.py db upgrade
```

```powershell
python run.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). Choose **Register an emergency** for public reporting or **Relief team sign-in** for an operational account.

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

The written form still supports a voice attachment to replace the two narrative fields. On that form, the reporter can stop, preview and submit. Authorities and active assigned volunteers can play the recording from the private request details. The public receipt contains only status information.

The match score combines TF-IDF text similarity with location, time and contact evidence. Where both reports have coordinates, the prototype considers pairs within 3 km. Where distance is unknown, it requires a matching contact or a matching landmark within the same district. The score is a heuristic for review. Independently reported needs can have similar wording, and paraphrases or translations can be missed. See the Phase 5 entry in [the decision log](docs/decision-log.md).

## Volunteer coordination

1. Sign in as a **Volunteer** and open **Volunteer profile & availability**. Select the categories you are willing to support and the skills you have. For example, to receive rescue offers, select both **Rescue** and **Rescue support**. Enter your location, equipment and workload limit, mark yourself available and save the profile.
2. Check any combination of skills, equipment and assistance categories. Enter additional service skills one per line. Authorities can see those details. Automatic matching uses the listed category and skill pairs.
3. On submission, the highest-ranked eligible volunteer gets an offer in **My assignments**. It reserves a workload slot. If nobody qualifies, the request waits. Saving an available profile or freeing a slot retries waiting requests. Volunteers can accept, decline, start work, post updates and finish. Each active assignment shows how many other volunteers accepted the same task, including those who started or completed it.
4. Authorities can verify the request and the automatic assignment afterward, assign additional volunteers, or cancel an assignment from **Volunteer matching and assignments**.

The default weights are distance 30%, skills 30%, availability 20%, equipment 10%, and workload 10%. To change them, use the five `MATCH_WEIGHT_*` settings in `.env.example`, keeping their sum at 100, then restart the app. Distance uses the Haversine formula. It contributes full points at the request location, falls to zero at 50 km, and contributes zero for unknown coordinates. Eligibility requires an available volunteer with spare capacity and a relevant skill in at least one assistance category they have selected.

## Verification commands

```powershell
python -m compileall app run.py wsgi.py
python -m pytest
```

## Planned phases

- Phase 2: verify the migration and authentication against PostgreSQL when a server is available.
- Phase 7 onward: resources, mapping, analytics, notifications, offline synchronization, and deployment verification.

See `docs/project-status.md` and `docs/decision-log.md` for the maintained implementation record.
