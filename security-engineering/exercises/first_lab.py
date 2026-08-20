"""Offline authorization fixture with an overgranting policy diagnostic."""

import argparse
import json
import tempfile
from pathlib import Path


def decision(root: Path, *, overgrant: bool) -> dict:
    request = {"principal": "synthetic-untrusted", "resource": "reports", "action": "delete", "label": "reports"}
    policy = {"role": "viewer", "resource_label": "reports", "allowed_actions": ["read"]}
    allowed = request["label"] == policy["resource_label"] if overgrant else request["action"] in policy["allowed_actions"]
    payload = {"request": request, "policy": policy, "decision": "allow" if allowed else "deny", "reason": "synthetic policy evaluation"}
    (root / "authorization.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return payload


def detect(payload: dict) -> None:
    if payload["decision"] == "allow" and payload["request"]["action"] not in payload["policy"]["allowed_actions"]:
        raise ValueError("overgrant: resource label does not authorize the requested action")


def run(mode: str) -> int:
    with tempfile.TemporaryDirectory(prefix="security-first-lab-") as directory:
        payload = decision(Path(directory), overgrant=mode == "failure")
        try:
            detect(payload)
        except ValueError as error:
            print(f"diagnostic: {error}")
            return 1 if mode == "failure" else 2
        print(f"decision: {payload['decision']}")
        return 0 if mode == "normal" else 2


def self_test() -> None:
    assert run("normal") == 0
    assert run("failure") == 1
    with tempfile.TemporaryDirectory(prefix="security-first-lab-check-") as directory:
        root = Path(directory)
        payload = decision(root, overgrant=False)
        assert payload["decision"] == "deny"
        assert not list(root.glob("*.secret"))
    assert not root.exists()
    print("self-test: permitted boundary, overgrant detector, denial check, and cleanup passed")


parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("normal", "failure", "self-test"), nargs="?", default="self-test")
args = parser.parse_args()
if args.mode == "self-test":
    self_test()
else:
    raise SystemExit(run(args.mode))
