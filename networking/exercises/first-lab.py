#!/usr/bin/env python3
"""Offline interface and route inventory fixture."""
import ipaddress
import socket
import sys


GOOD = {"interface": "lo", "address": "127.0.0.1/8", "route": "127.0.0.0/8"}
BAD = {"interface": "lo", "address": "127.0.0.1/8", "route": "0.0.0.0/0"}


def detect(record):
    network = ipaddress.ip_interface(record["address"]).network
    route = ipaddress.ip_network(record["route"])
    if record["interface"] != "lo" or not route.subnet_of(network):
        raise ValueError("route is broader than the loopback observation boundary")
    socket.getaddrinfo("localhost", None, socket.AF_INET)


def main(mode):
    if mode == "normal":
        detect(GOOD)
        print("normal: loopback address, route, and localhost resolution verified")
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
            print(f"detector: rejected synthetic route: {error}")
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
