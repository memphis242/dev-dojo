"""Offline operational signal fixture with a misleading-green diagnostic."""

import argparse
import json
import tempfile
from pathlib import Path


def signal(root: Path, *, degraded: bool) -> dict:
    payload = {
        "service": "synthetic-checkout",
        "owner": "team-synthetic",
        "health": "green",
        "dependency_timeout_count": 3 if degraded else 0,
        "invariant": "green requires zero dependency timeouts",
        "cleanup": "temporary timeline only",
    }
    (root / "timeline.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return payload


def detect(payload: dict) -> None:
    if payload["health"] == "green" and payload["dependency_timeout_count"] != 0:
        raise ValueError("misleading health: dependency timeout counter violates the green invariant")


def run(mode: str) -> int:
    with tempfile.TemporaryDirectory(prefix="deployment-first-lab-") as directory:
        payload = signal(Path(directory), degraded=mode == "failure")
        try:
            detect(payload)
        except ValueError as error:
            print(f"diagnostic: {error}")
            return 1 if mode == "failure" else 2
        print(json.dumps({"status": "ok", "owner": payload["owner"]}, sort_keys=True))
        return 0 if mode == "normal" else 2


def self_test() -> None:
    assert run("normal") == 0
    assert run("failure") == 1
    with tempfile.TemporaryDirectory(prefix="deployment-first-lab-check-") as directory:
        root = Path(directory)
        payload = signal(root, degraded=False)
        assert payload["dependency_timeout_count"] == 0
        assert not list(root.glob("*.pid"))
    assert not root.exists()
    print("self-test: normal signal, misleading-green detector, negative boundary, and cleanup passed")


parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("normal", "failure", "self-test"), nargs="?", default="self-test")
args = parser.parse_args()
if args.mode == "self-test":
    self_test()
else:
    raise SystemExit(run(args.mode))
