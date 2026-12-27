"""Measure bounded read bursts against a newly created loopback server and SQLite file."""
import argparse
import asyncio
import json
import logging
import math
import os
import platform
import statistics
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from sqlalchemy import insert
from waitress import create_server

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import EmergencyRequest, User
from app.models.incident import DisasterIncident

RESULT = Path("docs/testing/results/load.json")


async def wave(port, clients):
    async def visit():
        start = time.perf_counter()
        writer = None
        try:
            async with asyncio.timeout(30):
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                writer.write(b"GET / HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n")
                await writer.drain()
                data = await reader.read()
                success = data.startswith(b"HTTP/1.0 200") and b'id="incident-map"' in data
        except (OSError, TimeoutError):
            success = False
        finally:
            if writer:
                writer.close()
                await writer.wait_closed()
        return success, 1000 * (time.perf_counter() - start)

    start = time.perf_counter()
    responses = await asyncio.gather(*(visit() for _ in range(clients)))
    elapsed = time.perf_counter() - start
    values = sorted(v for _, v in responses)
    errors = sum(not ok for ok, _ in responses)
    return dict(clients=clients, errors=errors, error_pct=round(100*errors/clients, 2),
                mean_ms=round(statistics.mean(values), 2), median_ms=round(statistics.median(values), 2),
                p95_ms=round(values[math.ceil(.95*clients)-1], 2), requests_per_second=round(clients/elapsed, 2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--connections", type=int, choices=(80, 400), default=80)
    limit = parser.parse_args().connections
    output = RESULT if limit == 80 else RESULT.with_name("load-400-connections.json")
    logging.getLogger("waitress.queue").setLevel(logging.ERROR)
    results = dict(utc=datetime.now(timezone.utc).isoformat(), system=platform.platform(), cpu=platform.processor(),
                   logical_cpus=os.cpu_count(), python=platform.python_version(), workers=8,
                   connection_limit=limit, sizes=[])
    with TemporaryDirectory(prefix="relief-load-") as directory:
        TestingConfig.SQLALCHEMY_DATABASE_URI = "sqlite:///" + (Path(directory)/"fixture.sqlite").as_posix()
        TestingConfig.UPLOAD_FOLDER = str(Path(directory)/"uploads")
        app = create_app("testing")
        with app.app_context():
            db.create_all()
            user = User(full_name="Fictional coordinator", email="qa@example.invalid", phone="9000000001",
                        password_hash="unused", role="authority")
            db.session.add(user)
            db.session.flush()
            incident = DisasterIncident(name="Fictional load exercise", disaster_type="Flood", district="Wayanad",
                    location="Test site", description="Test", situation="Test", accessibility="Unknown", source="QA",
                    severity="medium", verified=True, authority_id=user.id, reported_at=datetime.now(timezone.utc))
            db.session.add(incident)
            db.session.commit()
            incident_id = incident.id
            # Use Waitress's default listen backlog. A small synthetic backlog measures
            # refused connections at the harness before workers receive the requests.
            server = create_server(app, host="127.0.0.1", port=0, threads=8, connection_limit=limit)
            runner = Thread(target=server.run, daemon=True)
            runner.start()
            try:
                previous = 0
                for size in (100, 1000, 10000):
                    db.session.execute(insert(EmergencyRequest), [
                        dict(request_code=f"qa-{i}", affected_person_name="Fictional household", contact_number="9000000000",
                             district="Wayanad", location_description="QA shelter", description="Test request",
                             disaster_type="Flood", required_assistance="Food", reported_severity="High",
                             assistance_quantities={"food":1}, food_required=True,
                             incident_id=incident_id if i % 10 == 0 else None) for i in range(previous, size)])
                    db.session.commit()
                    previous = size
                    series = dict(reports=size, linked=size//10, bursts=[])
                    results["sizes"].append(series)
                    for clients in (10, 50, 100, 500, 1000):
                        measurement = asyncio.run(wave(server.effective_port, clients))
                        series["bursts"].append(measurement)
                        output.write_text(json.dumps(results, indent=2), encoding="utf-8")
                        if measurement["errors"] or measurement["p95_ms"] > 5000:
                            break  # Escalate only while dashboard responses remain usable.
            finally:
                server.close()
                runner.join(timeout=5)
                db.session.remove()
                db.engine.dispose()
            if os.name == "nt":
                # The venv launcher can have a different PID from the actual Python process.
                command = f"(Get-Process -Id {os.getpid()}).PeakWorkingSet64"
                peak = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", command], text=True)
                results["combined_peak_working_set_bytes"] = int(peak.strip())
                output.write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
