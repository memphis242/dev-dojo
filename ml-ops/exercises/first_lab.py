"""Offline model-evidence fixture with preprocessing-version diagnostics."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path


def evidence(root: Path, *, wrong_preprocessing: bool) -> dict:
    model = b"synthetic-model-v1"
    model_path = root / "model.bin"
    model_path.write_bytes(model)
    payload = {
        "model_sha256": hashlib.sha256(model).hexdigest(),
        "input_shape": [1, 2],
        "preprocessing_version": "v1" if wrong_preprocessing else "v2",
        "expected_preprocessing_version": "v2",
        "score": 0.75,
    }
    (root / "evidence.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return payload


def detect(payload: dict) -> None:
    if payload["preprocessing_version"] != payload["expected_preprocessing_version"]:
        raise ValueError("preprocessing mismatch: score is not evidence for the expected input transform")
    if len(payload["input_shape"]) != 2:
        raise ValueError("input shape mismatch: reject the inference result")


def run(mode: str) -> int:
    with tempfile.TemporaryDirectory(prefix="mlops-first-lab-") as directory:
        payload = evidence(Path(directory), wrong_preprocessing=mode == "failure")
        try:
            detect(payload)
        except ValueError as error:
            print(f"diagnostic: {error}")
            return 1 if mode == "failure" else 2
        print(json.dumps({"status": "ok", "model_sha256": payload["model_sha256"]}, sort_keys=True))
        return 0 if mode == "normal" else 2


def self_test() -> None:
    assert run("normal") == 0
    assert run("failure") == 1
    with tempfile.TemporaryDirectory(prefix="mlops-first-lab-check-") as directory:
        root = Path(directory)
        payload = evidence(root, wrong_preprocessing=False)
        assert len(payload["model_sha256"]) == 64
        assert not list(root.glob("*.sock"))
    assert not root.exists()
    print("self-test: normal path, preprocessing detector, negative boundary, and cleanup passed")


parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("normal", "failure", "self-test"), nargs="?", default="self-test")
args = parser.parse_args()
if args.mode == "self-test":
    self_test()
else:
    raise SystemExit(run(args.mode))
