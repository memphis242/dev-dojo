#!/usr/bin/env python3
"""Offline delivery fixture whose detector binds deployment to an artifact digest."""
import hashlib
import sys
import tempfile
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(source, artifact, declared):
    actual_source = digest(source)
    actual_artifact = digest(artifact)
    if declared != actual_artifact:
        raise ValueError("deployment evidence does not match the produced artifact")
    return actual_source, actual_artifact


def run(broken):
    with tempfile.TemporaryDirectory(prefix="dojo-delivery-") as directory:
        root = Path(directory)
        source = root / "source.txt"
        artifact = root / "artifact.txt"
        source.write_text("synthetic release\n", encoding="utf-8")
        artifact.write_bytes(b"built synthetic release\n")
        declared = digest(source) if broken else digest(artifact)
        return verify(source, artifact, declared)


def main(mode):
    if mode == "normal":
        source_digest, artifact_digest = run(False)
        print(f"normal: source={source_digest} artifact={artifact_digest} deployment=approved")
        return 0
    if mode == "failure":
        try:
            run(True)
        except ValueError as error:
            print(f"failure: diagnostic: {error}", file=sys.stderr)
            return 1
        return 2
    if mode == "detect":
        try:
            run(True)
        except ValueError as error:
            print(f"detector: held deployment: {error}")
            return 0
        return 1
    if mode == "self-test":
        if main("normal") != 0 or main("failure") == 0 or main("detect") != 0:
            return 1
        print("self-test: normal, failure, detector, and cleanup passed")
        return 0
    print("usage: first-lab.py normal|failure|detect|self-test", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) == 2 else ""))
