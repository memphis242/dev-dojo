"""Offline replica evidence fixture with stale-generation diagnostics."""

import argparse
import json
import tempfile
from pathlib import Path


def report(root: Path, *, stale: bool) -> dict:
    expected = {"replicas": 2, "generation": 7}
    observed = {"replicas": 2, "ready": 2, "generation": 6 if stale else 7, "node": "node-synthetic-1"}
    payload = {"intended": expected, "observed": observed, "cleanup": "temporary evidence only"}
    (root / "evidence.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return payload


def detect(payload: dict) -> None:
    if payload["intended"]["generation"] != payload["observed"]["generation"]:
        raise ValueError("stale generation: readiness is insufficient; stop and reconcile the replica")


def run(mode: str) -> int:
    with tempfile.TemporaryDirectory(prefix="distributed-first-lab-") as directory:
        payload = report(Path(directory), stale=mode == "failure")
        try:
            detect(payload)
        except ValueError as error:
            print(f"diagnostic: {error}")
            return 1 if mode == "failure" else 2
        print("status: replicas ready at the expected generation")
        return 0 if mode == "normal" else 2


def self_test() -> None:
    assert run("normal") == 0
    assert run("failure") == 1
    with tempfile.TemporaryDirectory(prefix="distributed-first-lab-check-") as directory:
        root = Path(directory)
        payload = report(root, stale=False)
        assert payload["observed"]["generation"] == payload["intended"]["generation"]
        assert not list(root.glob("*.sock"))
    assert not root.exists()
    print("self-test: normal path, stale-generation detector, negative boundary, and cleanup passed")


parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("normal", "failure", "self-test"), nargs="?", default="self-test")
args = parser.parse_args()
if args.mode == "self-test":
    self_test()
else:
    raise SystemExit(run(args.mode))
