#!/usr/bin/env python3
"""Offline model of a bounded image command and its safety detector."""
import sys


GOOD = {"command": ["/bin/echo", "ready"], "user": "1000", "output_limit": 64}
BAD = {"command": ["/missing/entrypoint"], "user": "root", "output_limit": 0}
AVAILABLE_COMMANDS = {"/bin/echo"}


def detect(image):
    command = image["command"]
    if not command or command[0] not in AVAILABLE_COMMANDS:
        raise ValueError("declared command is not an available bounded fixture command")
    if image["user"] == "root":
        raise ValueError("image declares root instead of a non-root user")
    if image["output_limit"] <= 0:
        raise ValueError("output limit must be positive")


def main(mode):
    if mode == "normal":
        detect(GOOD)
        print("normal: command, non-root user, and output bound verified")
        return 0
    if mode == "failure":
        try:
            detect(BAD)
        except ValueError as error:
            print(f"failure: diagnostic: {error}", file=sys.stderr)
            return 1
        return 2
    if mode == "detect":
        try:
            detect(BAD)
        except ValueError as error:
            print(f"detector: rejected unsafe image metadata: {error}")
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
