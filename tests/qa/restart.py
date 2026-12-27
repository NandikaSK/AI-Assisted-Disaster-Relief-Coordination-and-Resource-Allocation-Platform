"""Kill and relaunch an owned test worker after a durable offline acknowledgement."""
import http.cookiejar
import json
import os
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor, Request
from uuid import uuid4

from tests.integration.test_requests import payload


def main():
    with TemporaryDirectory(prefix="relief-worker-recovery-") as directory:
        env = dict(os.environ, SECRET_KEY=secrets.token_urlsafe(48), DATABASE_URL="sqlite://",
                   UPLOAD_FOLDER=directory, PRIORITY_MODEL_ENABLED="false")
        fields = payload(owner="guest", client_id=str(uuid4()), mode="written")
        acknowledgements = []
        for attempt in range(2):
            server = subprocess.Popen([sys.executable, "-u", "-m", "tests.browser.offline_server", directory],
                                      env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, text=True)
            try:
                server.stdin.write("online\n")
                server.stdin.flush()
                base = "http://127.0.0.1:"+str(int(server.stdout.readline().strip()))
                browser = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
                csrf = json.load(browser.open(base+"/offline/session",timeout=10))["csrf"]
                post = Request(base+"/offline/submissions", data=urlencode(fields).encode(),headers={"X-CSRFToken":csrf})
                with browser.open(post,timeout=30) as response:
                    assert response.status == (201 if attempt==0 else 200)
                    receipt = json.load(response)
                    acknowledgements.append(receipt["request_code"])
                    assert browser.open(base+receipt["location"],timeout=10).status == 200
                server.stdin.write("count\n")
                server.stdin.flush()
                assert server.stdout.readline().strip()=="1:1"
            finally:
                server.kill()
                server.wait(timeout=15)
                server.stdin.close()
                server.stdout.close()
        assert acknowledgements[0] == acknowledgements[1]
        result = dict(utc=datetime.now(timezone.utc).isoformat(),process_starts=2,
                      http_statuses=[201,200],reports=1,sync_receipts=1,same_request=True)
        Path("docs/testing/results/restart.json").write_text(json.dumps(result,indent=2),encoding="utf-8")


if __name__ == "__main__":
    main()
