"""Loopback-only temporary test server controlled by the Chrome acceptance check."""

import sys
from pathlib import Path
from threading import Thread

from werkzeug.serving import make_server

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import EmergencyRequest, SyncReceipt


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
    finally:
        if server:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
