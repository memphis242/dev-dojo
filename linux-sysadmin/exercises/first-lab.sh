#!/bin/sh
set -eu

usage() {
    echo "usage: $0 normal|failure|detect|self-test" >&2
    exit 2
}

mode=${1:-}
case "$mode" in
normal)
    workspace=$(mktemp -d "${TMPDIR:-/tmp}/dojo-shell.XXXXXX")
    trap 'rm -rf "$workspace"' EXIT HUP INT TERM
    printf '%s\n' "safe shell fixture" >"$workspace/input.txt"
    test -f "$workspace/input.txt"
    printf 'normal: bounded workspace verified\n'
    ;;
failure)
    workspace=$(mktemp -d "${TMPDIR:-/tmp}/dojo-shell.XXXXXX")
    trap 'rm -rf "$workspace"' EXIT HUP INT TERM
    target="$workspace/../outside.txt"
    printf 'failure: unsafe target would escape workspace: %s\n' "$target" >&2
    exit 1
    ;;
detect)
    candidate=${2:-../outside.txt}
    case "$candidate" in
        /*|*..*)
            printf 'detector: rejected unsafe target %s\n' "$candidate"
            exit 0
            ;;
        *)
            printf 'detector: accepted bounded target %s\n' "$candidate"
            ;;
    esac
    ;;
self-test)
    "$0" normal >/dev/null
    if "$0" failure >/dev/null 2>&1; then
        echo 'self-test: failure fixture unexpectedly passed' >&2
        exit 1
    fi
    "$0" detect ../outside.txt >/dev/null
    test ! -e "${TMPDIR:-/tmp}/dojo-shell-fixture-residue"
    printf '%s\n' 'self-test: normal, failure, detector, and cleanup passed'
    ;;
*) usage ;;
esac
