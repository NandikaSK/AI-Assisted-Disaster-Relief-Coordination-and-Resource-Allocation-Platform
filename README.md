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

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) and sign in.

## Reporting and reviewing requests

Choose **Report an emergency** on the affected-person or volunteer dashboard. Enter the affected person's contact, location, counts, and assistance quantities. The form accepts a district and landmark when exact coordinates are unknown. A successful submission shows a unique request ID and a timestamp in UTC. **View requests** reopens the report and its status history.

Volunteers can track reports they submit on behalf of another person. An account is never linked from a matching contact number alone. Authority and administrator dashboards provide the full review queue. Open a report and use the status button to move through Submitted → Under Verification → Verified → In Progress → Completed. The optional review note is visible to the reporter.

Optional single-frame JPEG and PNG photos up to 12 megapixels are decoded and saved as JPEGs in the private upload folder. The configured HTTP body limit applies to the entire submission (5 MiB by default). Use a private, persistent directory for uploads when deploying.

## Configuration

Configuration is defined in `app/config.py` and loaded from `.env`. Local development uses SQLite by default. To use PostgreSQL later, set `DATABASE_URL` in `.env`, for example:

```text
DATABASE_URL=postgresql+psycopg://username:password@localhost:5432/disaster_relief
```

The project supports `development`, `testing`, and `production` configurations. Production deployments must provide a secure `SECRET_KEY`, PostgreSQL URL, HTTPS, and environment-managed secrets.

Public registration supports affected persons, volunteers, NGOs, and donors. Authority and administrator accounts cannot self-register. An operator with access to the application and database can provision one interactively, without placing its password in the command line:

```powershell
flask --app run.py create-authority
# Add --admin for an administrator account.
```

## Emergency priority recommendations

From the project root, run `python -m ml_training.train_priority` to reproduce the synthetic dataset, evaluation and Joblib pipeline. Set `PRIORITY_MODEL_ENABLED=true` in your local environment and restart the app. New submissions record a recommendation and its source. When inference is disabled or the artifact cannot be used, intake applies the documented fallback rules.

On the authority dashboard, open a recent request, choose a final priority and select **Save approved priority**. The original recommendation stays visible alongside the approved decision. Each decision records its reviewer and UTC timestamp. Requests submitted before this phase remain available for manual review.

The [model card](ml_training/README.md) covers the dataset search, feature schema, fallback rules, and limits of the synthetic evaluation.

## Reviewing possible duplicates

Each new emergency request is compared with active reports submitted within 72 hours. An authority or administrator can open **Authority Dashboard → Review possible duplicates** to see flagged pairs. Compare the descriptions, people, locations and assistance needs, then **Confirm duplicate** or **Dismiss match**. Both request IDs remain independently trackable after either decision. Confirmed and dismissed tabs retain the reviewer, time and optional note.

The match score combines TF-IDF text similarity with location, time and contact evidence. Where both reports have coordinates, the prototype considers pairs within 3 km. Where distance is unknown, it requires a matching contact or a matching landmark within the same district. The score is a heuristic for review. Independently reported needs can have similar wording, and paraphrases or translations can be missed. See the Phase 5 entry in [the decision log](docs/decision-log.md).

## Volunteer coordination

1. Sign in as a **Volunteer** and open **Volunteer profile & availability**. Select the categories you are willing to support and the skills you have. For example, to receive rescue offers, select both **Rescue** and **Rescue support**. Enter your location, equipment and workload limit, mark yourself available and save the profile.
2. As an **Authority** or **Admin**, open a verified request and choose **Volunteer matching and assignments**. Review each candidate's score breakdown before choosing **Approve** or **Dismiss**. Approved offers reserve a workload slot immediately.
3. In **My assignments**, the volunteer can accept or decline an offer, start work, post progress notes and complete the assignment. The authority can cancel active assignments and see their history. Completing a volunteer assignment releases its slot. Closing the emergency request is a separate authority decision.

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
