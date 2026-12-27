"""Loopback-only temporary test server controlled by the Chrome acceptance check."""

import sys
import secrets
from datetime import datetime, timezone
from pathlib import Path
from threading import Thread

from werkzeug.serving import make_server

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models.incident import DisasterIncident
from app.models import EmergencyRequest, SyncReceipt, User


def main(directory):
    TestingConfig.SQLALCHEMY_DATABASE_URI = "sqlite:///" + (directory / "test.db").as_posix()
    TestingConfig.UPLOAD_FOLDER = str(directory / "uploads")
    app = create_app("testing")
    # The browser test uses the supported rule-based configuration independently of a developer's .env.
    app.config.update(WTF_CSRF_ENABLED=True, PRIORITY_MODEL_ENABLED=False)
    with app.app_context():
        db.create_all()
    server, port = None, 0
    try:
        for line in sys.stdin:
            command = line.strip()
            if command == "online":
                server = make_server("127.0.0.1", port, app, threaded=True)
                port = server.server_port
                Thread(target=server.serve_forever, daemon=True).start()
                print(port, flush=True)
            elif command == "offline":
                server.shutdown()
                server.server_close()
                server = None
                print("offline", flush=True)
            elif command == "count":
                with app.app_context():
                    print(f"{db.session.query(EmergencyRequest).count()}:{db.session.query(SyncReceipt).count()}", flush=True)
            elif command == "create-reviewer":
                with app.app_context():
                    password = secrets.token_urlsafe(32)
                    reviewer = User(full_name="Browser reviewer", email="browser@example.org",
                                    phone="9123400000", role="authority")
                    reviewer.set_password(password)
                    db.session.add(reviewer)
                    db.session.commit()
                    for label in ("North", "South", "Unlocated"):
                        located = label != "Unlocated"
                        db.session.add(DisasterIncident(name="Browser flood "+label, disaster_type="Flood",
                            district="Wayanad", location="Test valley", description="Browser fixture",
                            situation="Assessment underway", severity="high", accessibility="Unknown",
                            source="Browser test team", reported_at=datetime.now(timezone.utc), verified=True,
                            authority_id=reviewer.id, latitude=11.62 if located else None,
                            longitude=76.14 if located else None))
                    db.session.commit()
                    print(password, flush=True)
    finally:
        if server:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
