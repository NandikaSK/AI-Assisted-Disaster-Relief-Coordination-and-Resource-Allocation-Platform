"""Start a disposable loopback PostgreSQL cluster, run pytest, then remove the cluster."""
import os
import secrets
import socket
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def main():
    binaries = Path(os.environ["PG_BIN"]).resolve(strict=True)
    with TemporaryDirectory(prefix="relief-qa-pg-") as directory:
        root = Path(directory)
        password = secrets.token_urlsafe(32)
        secret_file = root / "init-password"
        secret_file.write_text(password, encoding="ascii")
        data = root / "data"
        subprocess.run([binaries / "initdb", "-D", data, "-U", "relief", "-A", "scram-sha-256",
                        "--pwfile", secret_file, "--encoding=UTF8", "--no-locale"], check=True)
        secret_file.unlink()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        control = [binaries / "pg_ctl", "-D", data, "-w"]
        subprocess.run([*control, "-l", root / "postgres.log", "-o", f"-h 127.0.0.1 -p {port}", "start"], check=True)
        try:
            uri = f"postgresql+psycopg://relief:{password}@127.0.0.1:{port}/postgres"
            env = dict(os.environ, DATABASE_URL=uri, RELIEF_TEST_POSTGRES_URL=uri, SECRET_KEY=secrets.token_urlsafe(48))
            subprocess.run([sys.executable, "-m", "pytest", *sys.argv[1:]], env=env, check=True)
        finally:
            subprocess.run([*control, "-m", "fast", "stop"], check=True)


if __name__ == "__main__":
    main()
