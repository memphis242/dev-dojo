"""Trainer CLI for protected DojoService transitions."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .service import DojoService


def _emit_json(result: Any) -> None:
    print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True, default=str))


def _load_json_source(source: str | None, *, label: str) -> Any:
    if source in (None, "-"):
        text = sys.stdin.read()
        if not text.strip():
            raise ValueError(f"{label} JSON is required from stdin or a file")
        try:
            return json.loads(text)
        except json.JSONDecodeError as error:
            raise ValueError(f"{label} stdin is not valid JSON: {error.msg}") from error

    candidate = Path(source).expanduser()
    if candidate.exists():
        if not candidate.is_file():
            raise ValueError(f"{label} path is not a file: {candidate}")
        try:
            text = candidate.read_text(encoding="utf-8")
        except OSError as error:
            raise ValueError(f"unable to read {label} file {candidate}: {error}") from error
        if not text.strip():
            raise ValueError(f"{label} file is empty: {candidate}")
        try:
            return json.loads(text)
        except json.JSONDecodeError as error:
            raise ValueError(f"{label} file {candidate} is not valid JSON: {error.msg}") from error

    looks_like_path = candidate.suffix == ".json" or candidate.parent != Path(".") or any(
        separator in source for separator in ("/", "\\")
    )
    if looks_like_path:
        raise ValueError(f"{label} file does not exist: {candidate}")

    try:
        return json.loads(source)
    except json.JSONDecodeError as error:
        raise ValueError(f"{label} must be a JSON file path, '-' for stdin, or inline JSON: {error.msg}") from error


def _handle_prepare(service: DojoService, args: argparse.Namespace) -> dict[str, Any]:
    return service.prepare_lesson(args.lesson_id, _load_json_source(args.context_source, label="prepare context"))


def _handle_record_evaluation(service: DojoService, args: argparse.Namespace) -> dict[str, Any]:
    return service.record_evaluation(_load_json_source(args.body_source, label="evaluation body"))


def _handle_complete(service: DojoService, args: argparse.Namespace) -> dict[str, Any]:
    evaluation_id = args.evaluation_id if args.evaluation_id is not None else args.evaluation_id_pos
    mode = args.mode if args.mode is not None else args.mode_pos
    if evaluation_id is None:
        raise ValueError("evaluation id is required")
    if mode is None:
        raise ValueError("completion mode is required")
    return service.complete_lesson(args.lesson_id, evaluation_id, mode)


def _handle_rollback(service: DojoService, args: argparse.Namespace) -> dict[str, Any]:
    source_id = args.source_id if args.source_id is not None else args.source_id_pos
    if source_id is None:
        raise ValueError("source id is required")
    return service.rollback(args.lesson_id, source_id)


def _handle_apply_maintenance_evaluation(service: DojoService, args: argparse.Namespace) -> dict[str, Any]:
    return service.apply_maintenance_evaluation(args.evaluation_id)


def _handle_check_integrity(service: DojoService, args: argparse.Namespace) -> dict[str, Any]:
    return service.check_integrity()


def main(dojo_root=None):
    parser = argparse.ArgumentParser(description="Apply protected dojo trainer transitions")
    parser.add_argument("--root", type=Path, default=dojo_root)
    sub = parser.add_subparsers(dest="command", required=True)

    prepare = sub.add_parser("prepare", aliases=("prepare-lesson",))
    prepare.add_argument("lesson_id")
    prepare.add_argument("context_source", nargs="?", default="-")
    prepare.set_defaults(handler=_handle_prepare)

    record = sub.add_parser("record-evaluation")
    record.add_argument("body_source", nargs="?", default="-")
    record.set_defaults(handler=_handle_record_evaluation)

    complete = sub.add_parser("complete", aliases=("complete-lesson",))
    complete.add_argument("lesson_id")
    complete.add_argument("evaluation_id_pos", nargs="?")
    complete.add_argument("mode_pos", nargs="?")
    complete.add_argument("--evaluation-id")
    complete.add_argument("--mode", choices=("initial", "revalidation"))
    complete.set_defaults(handler=_handle_complete)

    rollback = sub.add_parser("rollback", aliases=("protected-rollback",))
    rollback.add_argument("lesson_id")
    rollback.add_argument("source_id_pos", nargs="?")
    rollback.add_argument("--source-id")
    rollback.set_defaults(handler=_handle_rollback)

    maintenance = sub.add_parser("apply-maintenance-evaluation")
    maintenance.add_argument("evaluation_id")
    maintenance.set_defaults(handler=_handle_apply_maintenance_evaluation)

    integrity = sub.add_parser("check-integrity")
    integrity.set_defaults(handler=_handle_check_integrity)

    args = parser.parse_args()
    if args.root is None:
        parser.error("dojo root is required")

    service = DojoService(args.root)
    try:
        result = args.handler(service, args)
    except (NotImplementedError, ValueError) as error:
        raise SystemExit(str(error)) from error

    _emit_json(result)


if __name__ == "__main__":
    main()
