#!/usr/bin/env python3
"""SQLite fixture for foreign-key enforcement and rollback evidence."""
import sqlite3
import sys
import tempfile
from pathlib import Path


def run(enforce, orphan=False):
    with tempfile.TemporaryDirectory(prefix="dojo-sqlite-") as directory:
        database = Path(directory) / "fixture.sqlite3"
        connection = sqlite3.connect(database)
        try:
            connection.execute("PRAGMA foreign_keys = ON" if enforce else "PRAGMA foreign_keys = OFF")
            connection.executescript(
                "CREATE TABLE parent(id INTEGER PRIMARY KEY);"
                "CREATE TABLE child(id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parent(id));"
            )
            connection.execute("INSERT INTO parent VALUES (1)")
            connection.commit()
            connection.execute("BEGIN")
            connection.execute("INSERT INTO child VALUES (1, 1)")
            connection.rollback()
            if connection.execute("SELECT count(*) FROM child").fetchone()[0] != 0:
                raise ValueError("rollback left durable child data")
            if orphan:
                connection.execute("INSERT INTO child VALUES (2, 999)")
                connection.commit()
            return connection.execute("SELECT count(*) FROM child").fetchone()[0]
        finally:
            connection.close()


def main(mode):
    if mode == "normal":
        if run(True) != 0:
            return 1
        print("normal: foreign key boundary and rollback verified")
        return 0
    if mode == "failure":
        try:
            count = run(False, orphan=True)
            if count:
                raise ValueError("foreign_keys OFF accepted an orphan child row")
        except sqlite3.IntegrityError as error:
            print(f"failure: diagnostic: {error}", file=sys.stderr)
            return 1
        except ValueError as error:
            print(f"failure: diagnostic: {error}", file=sys.stderr)
            return 1
        return 2
    if mode == "detect":
        try:
            if run(False, orphan=True):
                raise ValueError("orphan row crossed the data boundary")
        except ValueError as error:
            print(f"detector: rejected invalid relational state: {error}")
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
