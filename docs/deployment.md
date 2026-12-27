# Deployment and recovery

The [Phase 14 performance report](testing/PERFORMANCE_REPORT.md) records local saturation measurements. Stage the chosen worker and connection limits with the actual reverse proxy before choosing a peak-capacity target. Sign-in has a process-local eight-attempt window per peer and account per minute. Configure shared limits at the edge for multiple worker processes.

Use a supported Python with wheels for the dependencies (Python 3.14.4 was tested), PostgreSQL, persistent private storage and an HTTPS reverse proxy. The WSGI entry point selects production settings explicitly. The local Flask development server is for development.

## Configure the service

Run under a dedicated OS account from the project root, inside a virtual environment. Set environment variables in the host's service manager or secret store before launching either migrations or workers. A local private `.env` is also supported. Keep the same settings across restarts and instances.

| Variable | Deployment value |
| --- | --- |
| `SECRET_KEY` | Generate a private value once with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Supply it to every instance. Changing it invalidates existing sessions and signed tracking links. |
| `DATABASE_URL` | Use `postgresql+psycopg://USER:ENCODED_PASSWORD@HOST:5432/DBNAME`. Percent-encode reserved credential characters. Use the provider's TLS settings for a remote server. The migration account needs DDL rights on the application schema. Runtime needs table and sequence access. |
| `TRUSTED_HOSTS` | Comma-separated public hostnames accepted by the application, such as `relief.example.org`. |
| `UPLOAD_FOLDER` | Absolute persistent directory writable by the service and excluded from public static serving. Multiple instances must share the same files. |
| `MAX_CONTENT_LENGTH` | Entire request limit in bytes. Default 5242880. Align the proxy and WSGI limits. |
| `PRIORITY_MODEL_ENABLED`, `MODEL_PATH` | Set `false` for rules. To enable the synthetic demonstration, train under the deployed scikit-learn version and supply a trusted read-only Joblib path outside uploads. |
| `MATCH_WEIGHT_DISTANCE/SKILLS/AVAILABILITY/EQUIPMENT/WORKLOAD` | Five separate variables prefixed with `MATCH_WEIGHT_`. Defaults are 30, 30, 20, 10 and 10. Values must total 100. |

## Install, migrate and start

Provision the database and private directories first. Use one release process to run migrations before web traffic. For an existing installation take a recoverable backup first.

```sh
python -m pip install -r requirements-runtime.txt
python -m pip check
python -m flask --app wsgi:app db upgrade
python -m flask --app wsgi:app db current
python -m flask --app wsgi:app db check
```

On a new installation, provision the first authority using the interactive prompt. Enter the password at the prompt.

```sh
python -m flask --app wsgi:app create-authority
```

Run Waitress as a supervised service with the project as its working directory. This command assumes the TLS proxy runs on the same host.

```sh
python -m waitress --listen=127.0.0.1:8000 --url-scheme=https --max-request-body-size=5242880 wsgi:app
```

Have the proxy redirect HTTP to HTTPS, preserve the validated public Host header, forward requests to loopback and enforce appropriate limits on public intake and sign-in. Do not expose the worker port or map the upload directory as a public file alias. Avoid logging receipt URLs, report bodies, cookies and query parameters in proxy or monitoring logs. Serve the service worker at its application-defined path. Keep authenticated pages and receipts out of shared proxy caches. Use the service manager's restart-on-failure policy and monitor database connectivity, disk capacity and HTTP error rates. [Flask deployment with Waitress](https://flask.palletsprojects.com/en/stable/deploying/waitress/)

## Release checks and recovery

1. Run the test suite against a dedicated database as described in the [verification report](verification.md). Apply and check migrations in a staging copy of the deployment database.
2. Through the real HTTPS hostname, check the homepage, restricted dashboard redirect, sign-in, a disposable report and its private receipt. Verify media survives a process restart. Prepare the offline form, disconnect and reconnect on a target device.
3. Back up PostgreSQL using `pg_dump --format=custom --file=relief.dump --dbname=disaster_relief` with credentials supplied to the PostgreSQL client through its protected configuration. Back up the private upload volume at the same recovery point by pausing writes during both backups. Preserve the application version, secret and model configuration securely.
4. To recover, restore into a **fresh** database using `pg_restore --exit-on-error --dbname=disaster_relief_restore relief.dump`. Restore the matching uploads into a private directory and start the matching application release against them. Check migration revision, report counts, private media and a signed receipt before switching traffic. An application downgrade alone cannot reverse a data migration.

The repository contains the deployable entry point and instructions. Host provisioning, public TLS verification, capacity testing and a restore rehearsal remain deployment-site work.
