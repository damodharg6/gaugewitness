"""Attacks the running plant and checks what the witness does. Needs `make up`; uses only Python itself.

python3 backend/scripts/e2e.py            one attack, about three minutes
python3 backend/scripts/e2e.py --all      all lies and tricks on the camera, half an hour; writes ai/results/e2e.json
"""

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DESK, PLANT = "http://127.0.0.1:8030", "http://127.0.0.1:8031"
CALM = {"agree", "watch"}
# What must be named, and which names are also acceptable on the way there
LIES = {kind: "screen_false" for kind in ("freeze", "replay", "shift", "drift", "scale")}
FAULTS = {"old_film": "camera_wrong", "still": "blind", "covered": "blind"}


def call(url: str, method: str = "GET", body: dict[str, Any] | None = None) -> tuple[int, bytes]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data, {"Content-Type": "application/json"}, method=method)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=10) as answer:  # noqa: S310 - both addresses are fixed above
            return answer.status, answer.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def get(url: str) -> Any:
    status, data = call(url)
    if status != 200:
        raise SystemExit(f"FAILED  {url} answered {status}")
    return json.loads(data)


def check(name: str, good: bool, detail: object = "") -> None:
    print("ok     " if good else "FAILED ", name, detail, flush=True)
    if not good:
        call(f"{PLANT}/attack", "DELETE")
        sys.exit(1)


def wait(name: str, seconds: int, ask: Any) -> Any:
    end = time.time() + seconds
    while time.time() < end:
        found = ask()
        if found:
            return found
        time.sleep(1)
    check(name, False, f"nothing after {seconds} s")
    return None


def newest() -> dict[str, Any]:
    history: list[dict[str, Any]] = get(f"{DESK}/api/history?seconds=1")
    return history[-1] if history else {}


def calm_for(seconds: int) -> bool:
    history = get(f"{DESK}/api/history?seconds={seconds}")
    return len(history) >= seconds * 0.9 and all(f["verdict"] in CALM and f["plant"] is not None for f in history)


def trick(kind: str, expected: str) -> dict[str, Any]:
    """Starts one trick, waits for the alarm with the right name, and stops the trick again."""
    wait("the witness is calm before the trick", 400, lambda: calm_for(45))
    before = {i["number"] for i in get(f"{DESK}/api/incidents")}
    began = time.time()
    where = "attack" if kind in LIES else "fault"
    check(f"{kind}: the trick starts", call(f"{PLANT}/{where}", "POST", {"kind": kind})[0] == 202)

    def opened() -> Any:
        return next((i for i in get(f"{DESK}/api/incidents") if i["number"] not in before), None)

    incident = wait(f"{kind}: alarm", 300, opened)
    alarm = time.time() - began
    wait(f"{kind}: the right name", 240, lambda: newest().get("verdict") == expected)
    named = time.time() - began
    check(f"{kind}: named {expected}", True, f"alarm after {alarm:.0f} s, right name after {named:.0f} s")
    number, out = incident["number"], {"alarm_after": round(alarm), "named_after": round(named)}
    if expected != "blind":

        def written() -> Any:
            status, data = call(f"{DESK}/api/incidents/{number}/report")
            return json.loads(data) if status == 200 and opened()["verdict"] == expected else None

        report = wait(f"{kind}: report", 180, written)
        steps = report["steps"]
        good = len(steps) >= 3 and all(1 <= s["source"] <= len(report["sources"]) for s in steps)
        check(f"{kind}: report with sources", good, f"by {report['written_by']}, {len(steps)} steps")
        out |= {"report_after": round(time.time() - began), "written_by": report["written_by"]}
    check(f"{kind}: the trick stops", call(f"{PLANT}/attack", "DELETE")[0] == 202)
    healed = time.time()
    wait(
        f"{kind}: closed",
        300,
        lambda: next(i["ended"] for i in get(f"{DESK}/api/incidents") if i["number"] == number),
    )
    return out | {"closed_after": round(time.time() - healed)}


def separated() -> None:
    """Who may talk to whom? The desk and the judge must not reach the plant."""
    compose = shlex.split(os.environ.get("COMPOSE", "docker compose"))
    for service, host, port, allowed in (
        ("desk", "plant", 4840, False),
        ("bench", "plant", 4840, False),
        ("tap", "plant", 4840, True),
        ("desk", "nats", 4222, True),
    ):
        code = f"import socket; socket.create_connection(('{host}', {port}), 3)"
        done = subprocess.run(  # noqa: S603
            [*compose, "exec", "-T", service, "python", "-c", code], cwd=ROOT, capture_output=True, check=False
        )
        reached = done.returncode == 0
        # A refused connection or an unknown name ends in a Python error. Anything else means that nobody was asked
        if not reached and b"Traceback" not in done.stderr:
            check(f"{service} can be asked", False, done.stderr[-200:])
        check(f"{service} {'reaches' if allowed else 'cannot reach'} {host}:{port}", reached == allowed)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--all", action="store_true")
    everything = parser.parse_args().all
    wait("the desk is up", 120, lambda: call(f"{DESK}/api/health")[0] == 200 and get(f"{DESK}/api/health")["ok"])
    call(f"{PLANT}/attack", "DELETE")
    tricks = {**LIES, **FAULTS} if everything else {"freeze": LIES["freeze"]}
    results = {kind: trick(kind, name) for kind, name in tricks.items()}

    if everything:
        (ROOT / "ai" / "results" / "e2e.json").write_text(json.dumps(results, indent=1) + "\n")
    opened = next(e for e in get(f"{DESK}/api/ledger?count=500") if e["body"]["event"] == "opened")
    status, picture = call(f"{DESK}/api/evidence/{opened['body']['picture']}")
    check("the picture of the alarm is kept", status == 200 and picture[:2] == b"\xff\xd8", f"{len(picture)} bytes")
    check("the log is whole", get(f"{DESK}/api/ledger/check")["whole"])
    number = opened["body"]["incident"]
    answer = {"by": "somebody", "note": "All fine here"}
    check("nobody answers without a token", call(f"{DESK}/api/incidents/{number}/answer", "POST", answer)[0] == 401)
    separated()
    print("everything works")


if __name__ == "__main__":
    main()
