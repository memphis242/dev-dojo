"""Offline desired-state fixture with identity-drift diagnostics."""

import argparse
import json
import tempfile
from pathlib import Path


def observe(root: Path, *, drifted: bool) -> dict:
    desired = {"resource": "synthetic-service", "identity": "svc-a", "size": 1}
    observed = {"resource": "synthetic-service", "identity": "svc-b" if drifted else "svc-a", "size": 1}
    (root / "desired.json").write_text(json.dumps(desired, sort_keys=True) + "\n")
    (root / "observed.json").write_text(json.dumps(observed, sort_keys=True) + "\n")
    action = "delete-and-create" if desired["identity"] != observed["identity"] else "no-op"
    report = {"desired": desired, "observed": observed, "proposed_action": action}
    (root / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def detect(report: dict) -> None:
    if report["desired"]["identity"] != report["observed"]["identity"]:
        raise ValueError("identity drift: stop before delete-and-create; verify resource identity")


def run(mode: str) -> int:
    with tempfile.TemporaryDirectory(prefix="iac-first-lab-") as directory:
        root = Path(directory)
        report = observe(root, drifted=mode == "failure")
        try:
            detect(report)
        except ValueError as error:
            print(f"diagnostic: {error}")
            return 1 if mode == "failure" else 2
        print(json.dumps({"status": "ok", "proposed_action": report["proposed_action"]}, sort_keys=True))
        return 0 if mode == "normal" else 2


def self_test() -> None:
    assert run("normal") == 0
    assert run("failure") == 1
    with tempfile.TemporaryDirectory(prefix="iac-first-lab-check-") as directory:
        root = Path(directory)
        report = observe(root, drifted=False)
        assert report["proposed_action"] == "no-op"
        assert not list(root.glob("*.lock"))
    assert not root.exists()
    print("self-test: normal path, identity-drift detector, negative boundary, and cleanup passed")


parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("normal", "failure", "self-test"), nargs="?", default="self-test")
args = parser.parse_args()
if args.mode == "self-test":
    self_test()
else:
    raise SystemExit(run(args.mode))
