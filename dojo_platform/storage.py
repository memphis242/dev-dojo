"""Process-safe, journaled JSON storage for one independent dojo."""

from __future__ import annotations

import copy
import fcntl
import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from threading import RLock, local
from typing import Any, Iterator

SCHEMA_VERSION = 1
LEDGERS = ("reviews.json", "review_attempts.json", "submissions.json", "evaluations.json", "practice_sessions.json")
DATA_FILES = ("curriculum.json", "state.json", *LEDGERS, "capstone.json")
_MISSING = object()


class JsonStore:
    """A small atomic store with a durable before-image transaction journal."""

    def __init__(self, dojo_root: str | os.PathLike[str]):
        resolved = Path(dojo_root).resolve()
        self.root = resolved.parent if resolved.name == "data" else resolved
        self.data = resolved if resolved.name == "data" else resolved / "data"
        if not self.data.is_dir():
            raise ValueError(f"dojo data directory does not exist: {self.data}")
        self.lock_path = self.data / ".dojo-data.lock"
        self.journal_path = self.data / ".transaction-journal.json"
        self.legacy_journal_path = self.data / ".dojo-journal.json"
        self._lock = RLock()
        self._local = local()

    def _path(self, name: str) -> Path:
        if not isinstance(name, str) or name not in DATA_FILES:
            raise ValueError(f"unknown dojo store: {name!r}")
        path = self.data / name
        if path.parent != self.data or path.name != name:
            raise ValueError("invalid dojo store path")
        return path

    def _validate_value(self, name: str, value: Any) -> dict[str, Any]:
        self._path(name)
        if not isinstance(value, dict) or value.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(f"{name} must be a version {SCHEMA_VERSION} JSON object")
        return value

    def _read_file(self, name: str, default: Any = _MISSING) -> dict[str, Any]:
        path = self._path(name)
        try:
            with path.open(encoding="utf-8") as source:
                value = json.load(source)
        except FileNotFoundError:
            if default is not _MISSING:
                return copy.deepcopy(default)
            raise ValueError(f"required dojo store is missing: {name}") from None
        except json.JSONDecodeError as error:
            raise ValueError(f"invalid JSON in {name}: {error.msg}") from error
        return self._validate_value(name, value)

    def _fsync_directory(self) -> None:
        descriptor = os.open(self.data, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _write_path(self, path: Path, value: Any) -> None:
        descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=self.data)
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as destination:
                json.dump(value, destination, ensure_ascii=False, sort_keys=True, indent=2)
                destination.write("\n")
                destination.flush()
                os.fsync(destination.fileno())
            os.replace(temporary, path)
            self._fsync_directory()
        finally:
            if temporary.exists():
                temporary.unlink()

    def _write_unlocked(self, name: str, value: dict[str, Any]) -> None:
        self._write_path(self._path(name), self._validate_value(name, value))

    _write_data_file = _write_unlocked

    def _journal_images(self, journal: dict[str, Any]) -> dict[str, dict[str, Any]]:
        images = journal.get("before_images", journal.get("snapshots", journal.get("stores")))
        if not isinstance(images, dict) or not images:
            raise ValueError("transaction journal is missing before images")
        if set(images) - set(DATA_FILES):
            raise ValueError("transaction journal contains unknown stores")
        return {name: self._validate_value(name, image) for name, image in images.items()}

    def _recover_unlocked(self) -> bool:
        journals = [p for p in (self.journal_path, self.legacy_journal_path) if p.exists()]
        if len(journals) > 1:
            raise ValueError("multiple transaction journals require manual inspection")
        if not journals:
            return False
        journal_path = journals[0]
        try:
            with journal_path.open(encoding="utf-8") as source:
                journal = json.load(source)
        except json.JSONDecodeError as error:
            raise ValueError("transaction journal contains invalid JSON") from error
        if not isinstance(journal, dict):
            raise ValueError("transaction journal must contain an object")
        status = journal.get("status", "prepared")
        if status not in {"prepared", "committed"}:
            raise ValueError(f"transaction journal has unknown status: {status!r}")
        images = self._journal_images(journal)
        if status == "prepared":
            for name, image in images.items():
                self._write_unlocked(name, image)
        journal_path.unlink()
        self._fsync_directory()
        return True

    @contextmanager
    def _process_lock(self) -> Iterator[None]:
        with self.lock_path.open("a+b") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    def recover(self) -> bool:
        with self._lock:
            with self._process_lock():
                return self._recover_unlocked()

    def _active(self) -> dict[str, dict[str, Any]] | None:
        return getattr(self._local, "records", None)

    def read(self, name: str, default: Any = _MISSING) -> dict[str, Any]:
        self._path(name)
        if self._active() is not None:
            raise RuntimeError("read inside a write transaction is not supported")
        with self._lock:
            with self._process_lock():
                self._recover_unlocked()
                return copy.deepcopy(self._read_file(name, default))

    def snapshot(self, *names: str) -> dict[str, dict[str, Any]]:
        requested = tuple(dict.fromkeys(names or DATA_FILES))
        for name in requested:
            self._path(name)
        if self._active() is not None:
            raise RuntimeError("snapshot inside a write transaction is not supported")
        with self._lock:
            with self._process_lock():
                self._recover_unlocked()
                return {name: copy.deepcopy(self._read_file(name)) for name in requested}

    @contextmanager
    def transaction(self, *names: str) -> Iterator[dict[str, dict[str, Any]]]:
        requested = tuple(dict.fromkeys(names or DATA_FILES))
        for name in requested:
            self._path(name)
        if self._active() is not None:
            raise RuntimeError("nested write transactions are not supported")
        with self._lock:
            with self._process_lock():
                self._recover_unlocked()
                records = {name: self._read_file(name) for name in requested}
                before = copy.deepcopy(records)
                journal = {"journal_version": 1, "transaction_id": f"txn-{uuid.uuid4().hex}", "status": "prepared", "before_images": before}
                self._write_path(self.journal_path, journal)
                self._local.records = records
                try:
                    yield records
                    for name in requested:
                        if records[name] != before[name]:
                            self._write_unlocked(name, records[name])
                    journal["status"] = "committed"
                    self._write_path(self.journal_path, journal)
                    self.journal_path.unlink()
                    self._fsync_directory()
                except BaseException:
                    for name, image in before.items():
                        self._write_unlocked(name, image)
                    if self.journal_path.exists():
                        self.journal_path.unlink()
                        self._fsync_directory()
                    raise
                finally:
                    self._local.records = None

    def write(self, name: str, value: dict[str, Any]) -> None:
        if self._active() is not None:
            raise RuntimeError("write inside a write transaction is not supported")
        replacement = copy.deepcopy(self._validate_value(name, value))
        with self.transaction(name) as records:
            records[name] = replacement


def empty_ledger(dojo_id: str) -> dict[str, Any]:
    if not isinstance(dojo_id, str) or not dojo_id.strip():
        raise ValueError("dojo_id must be non-empty text")
    return {"schema_version": SCHEMA_VERSION, "dojo_id": dojo_id.strip(), "items": []}
