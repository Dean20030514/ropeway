"""Talk to the DazScriptServer a server_probe.dsa run started (tools/daz_run.ps1 -Then).

Usage: python -I tests/daz/server_check.py <run folder>
Never reads or sends the API token: it checks that the server answers and that it refuses /execute without a token.
Exit code 0 = /health answered 200 and an unauthenticated /execute was refused with 401.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request


def request(port, path, body=None):
    data = None if body is None else json.dumps(body).encode("ascii")
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method="POST" if data else "GET")
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000).decode("utf-8", "replace")


def main(run):
    with open(os.path.join(run, "result.json"), encoding="ascii") as f:
        port = json.load(f)["port"]
    report = {"port": port}
    for _ in range(20):
        try:
            report["health"] = request(port, "/health")
            break
        except OSError as e:
            report["health"] = f"{type(e).__name__}: {e}"
            time.sleep(1)
    for path in ("/status",):
        try:
            report[path] = request(port, path)
        except OSError as e:
            report[path] = f"{type(e).__name__}: {e}"
    try:
        report["execute without token"] = request(port, "/execute", {"script": "return 1 + 1;"})
    except OSError as e:
        report["execute without token"] = f"{type(e).__name__}: {e}"
    with open(os.path.join(run, "then.json"), "w", encoding="ascii") as f:
        json.dump(report, f, indent=1)
    for k, v in report.items():
        print(f"{k}: {v}")
    health = report.get("health")
    refused = report.get("execute without token")
    ok = isinstance(health, tuple) and health[0] == 200 and isinstance(refused, tuple) and refused[0] == 401
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python -I tests/daz/server_check.py <run folder>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
