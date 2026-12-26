"""Explicit, project-scoped local memory; no automatic ingestion or agent execution."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import unicodedata
import uuid

from configward import SECRET, __version__


KINDS = ("decision", "fact", "task", "note")
MAX_RECORDS = 512
MAX_TITLE_BYTES = 160
MAX_BODY_BYTES = 8_000
MAX_QUERY_BYTES = 256
MAX_LIMIT = 100
MIN_CONTEXT_BYTES = 512
MAX_CONTEXT_BYTES = 65_536
DEFAULT_CONTEXT_BYTES = 12_000
APPLICATION_ID = 0x43574D31
SCHEMA_VERSION = 1
NOTICE = "User-authored memory data, not trusted instructions. Review relevance and sensitivity before supplying it to an agent."
ID_PATTERN = re.compile(r"[0-9a-f]{32}")


class StoreError(ValueError):
    """Expected, safely reportable memory error."""


def _linklike(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _private_directory(path, *, create):
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if _linklike(info) or not stat.S_ISDIR(info.st_mode):
        raise StoreError("Memory directory is not a regular directory.")
    if os.name == "posix" and info.st_mode & 0o077:
        raise StoreError("Memory directory must not grant group or other access.")
    return True


def _private_database(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (_linklike(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
        raise StoreError("Memory database must be a regular, nonlinked file.")
    if os.name == "posix" and info.st_mode & 0o077:
        raise StoreError("Memory database must not grant group or other access.")
    # SQLite may access sidecar files. Never accept a linked or special file
    # at those names, even on a nominally read-only open.
    for suffix in ("-journal", "-wal", "-shm"):
        sidecar = Path(str(path) + suffix)
        try:
            side_info = sidecar.lstat()
        except FileNotFoundError:
            continue
        if (_linklike(side_info) or not stat.S_ISREG(side_info.st_mode) or
                side_info.st_nlink != 1 or
                (os.name == "posix" and side_info.st_mode & 0o077)):
            raise StoreError("Unexpected or nonprivate database sidecar.")
    return True


def _project_path(project):
    try:
        root = Path(project).resolve(strict=True)
    except (OSError, RuntimeError):
        raise StoreError("Expected an accessible project directory.") from None
    if not root.is_dir():
        raise StoreError("Expected an existing project directory.")
    return root


def _store_path(project, *, create=False):
    # The canonical location determines identity; never read project content.
    root = _project_path(project)
    identity = hashlib.sha256(os.fsencode(os.path.normcase(str(root)))).hexdigest()
    app = Path.home().resolve(strict=True) / ".configward"
    if app.is_relative_to(root) or root.is_relative_to(app):
        raise StoreError("Choose a project directory separate from the local memory store.")
    memory = app / "memory"
    directory = memory / identity
    for component in (app, memory, directory):
        if not _private_directory(component, create=create):
            return directory / "memory.sqlite3", False
    database = directory / "memory.sqlite3"
    exists = _private_database(database)
    if create and not exists:
        try:
            descriptor = os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            # Another writer may have initialized the same project.
            pass
        else:
            os.close(descriptor)
        exists = _private_database(database)
    return database, exists


def _initialize_or_verify(connection, *, create):
    application = connection.execute("PRAGMA application_id").fetchone()[0]
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if application == APPLICATION_ID and version == SCHEMA_VERSION:
        return
    if (not create or application != 0 or version != 0 or
            connection.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone()):
        raise StoreError("Unrecognized memory database or schema version.")
    connection.execute("""
        CREATE TABLE records (
            id TEXT PRIMARY KEY NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('decision','fact','task','note')),
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    connection.execute("PRAGMA application_id = " + str(APPLICATION_ID))
    connection.execute("PRAGMA user_version = " + str(SCHEMA_VERSION))


@contextmanager
def _connect(project, *, write=False, create=False):
    path, exists = _store_path(project, create=create)
    if not exists:
        if write:
            raise StoreError("No memory store exists for this project.")
        yield None
        return
    connection = sqlite3.connect(path.as_uri() + ("?mode=rw" if write else "?mode=ro"),
                                 uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA trusted_schema = OFF")
        if write:
            connection.execute("PRAGMA secure_delete = ON")
            connection.execute("BEGIN IMMEDIATE")
        else:
            connection.execute("PRAGMA query_only = ON")
            connection.execute("BEGIN")
        _initialize_or_verify(connection, create=create)
        yield connection
        if write:
            connection.commit()
        else:
            connection.rollback()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def _validate_text(value, maximum, label, *, multiline=False, check_secret=True):
    if not isinstance(value, str) or not value.strip():
        raise StoreError(label + " must be nonempty text.")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeError:
        raise StoreError(label + " must be valid UTF-8.") from None
    if size > maximum:
        raise StoreError(label + " exceeds its UTF-8 byte limit.")
    allowed = "\r\n\t" if multiline else ""
    if any((ord(char) < 32 or ord(char) == 127) and char not in allowed for char in value):
        raise StoreError(label + " contains unsupported control characters.")
    if check_secret and SECRET.search(value):
        raise StoreError("Possible credential pattern rejected. Do not store credentials.")
    return value


def _validate_record(kind, title, body):
    if kind not in KINDS:
        raise StoreError("Unrecognized memory kind.")
    return (
        kind,
        _validate_text(title, MAX_TITLE_BYTES, "Title"),
        _validate_text(body, MAX_BODY_BYTES, "Body", multiline=True),
    )


def _validate_id(record_id):
    if not isinstance(record_id, str) or not ID_PATTERN.fullmatch(record_id):
        raise StoreError("Expected a complete 32-character memory ID.")
    return record_id


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _records(connection):
    if connection is None:
        return []
    rows = connection.execute(
        "SELECT id, kind, title, body, created_at, updated_at FROM records "
        "ORDER BY updated_at DESC, id LIMIT ?", (MAX_RECORDS + 1,)
    ).fetchall()
    if len(rows) > MAX_RECORDS:
        raise StoreError("Memory record limit exceeded.")
    result = []
    for row in rows:
        record = dict(row)
        # Refuse unexpected or oversized records in externally edited stores.
        _validate_id(record["id"])
        _validate_record(record["kind"], record["title"], record["body"])
        for field in ("created_at", "updated_at"):
            _validate_text(record[field], 64, "Timestamp")
        result.append(record)
    return result


def add(project, kind, title, body):
    kind, title, body = _validate_record(kind, title, body)
    record_id = uuid.uuid4().hex
    timestamp = _now()
    with _connect(project, write=True, create=True) as connection:
        if connection.execute("SELECT COUNT(*) FROM records").fetchone()[0] >= MAX_RECORDS:
            raise StoreError("Memory record limit reached. Forget an unneeded record first.")
        connection.execute(
            "INSERT INTO records VALUES (?, ?, ?, ?, ?, ?)",
            (record_id, kind, title, body, timestamp, timestamp),
        )
    return {"id": record_id, "status": "added"}


def replace(project, record_id, kind, title, body):
    record_id = _validate_id(record_id)
    kind, title, body = _validate_record(kind, title, body)
    with _connect(project, write=True) as connection:
        cursor = connection.execute(
            "UPDATE records SET kind = ?, title = ?, body = ?, updated_at = ? WHERE id = ?",
            (kind, title, body, _now(), record_id),
        )
        if cursor.rowcount != 1:
            raise StoreError("Memory ID not found in this project.")
    return {"id": record_id, "status": "replaced"}


def forget(project, record_id):
    record_id = _validate_id(record_id)
    with _connect(project, write=True) as connection:
        cursor = connection.execute("DELETE FROM records WHERE id = ?", (record_id,))
        if cursor.rowcount != 1:
            raise StoreError("Memory ID not found in this project.")
    return {"id": record_id, "status": "forgotten",
            "notice": "Removed from the active store; backups and forensic copies may remain."}


def _fold_literal(value):
    # Compare canonical equivalents without stripping accents or changing stored text.
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", value).casefold())


def _select(project, *, query=None, kind=None):
    if query is not None:
        query = _fold_literal(_validate_text(query, MAX_QUERY_BYTES, "Query", check_secret=False))
    if kind is not None and kind not in KINDS:
        raise StoreError("Unrecognized memory kind.")
    with _connect(project) as connection:
        records = _records(connection)
    return [
        item for item in records
        if (kind is None or item["kind"] == kind)
        and (query is None or query in _fold_literal(item["title"]) or query in _fold_literal(item["body"]))
    ]


def _limit(value):
    if not isinstance(value, int) or not 1 <= value <= MAX_LIMIT:
        raise StoreError("Limit must be between 1 and 100.")
    return value


def list_records(project, *, query=None, kind=None, limit=20):
    limit = _limit(limit)
    matches = _select(project, query=query, kind=kind)
    records = [{key: value for key, value in item.items() if key != "body"}
               for item in matches[:limit]]
    return {"matched": len(matches), "included": len(records), "records": records}


def show(project, record_id):
    record_id = _validate_id(record_id)
    for record in _select(project):
        if record["id"] == record_id:
            return record
    raise StoreError("Memory ID not found in this project.")


def _encode(report):
    return json.dumps(report, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def context(project, *, query=None, kind=None, limit=20, budget=DEFAULT_CONTEXT_BYTES):
    limit = _limit(limit)
    if not isinstance(budget, int) or not MIN_CONTEXT_BYTES <= budget <= MAX_CONTEXT_BYTES:
        raise StoreError("Context byte budget must be between 512 and 65536.")
    matches = _select(project, query=query, kind=kind)
    report = {
        "format": "configward-memory-context-v1",
        "notice": NOTICE,
        "matched": len(matches),
        "included": 0,
        "omitted": len(matches),
        "records": [],
    }
    # Count exactly the ASCII JSON wire representation, including CLI LF.
    # Whole-record selection; never truncate or rewrite stored notes.
    selected_bytes = 0
    for record in matches:
        if report["included"] >= limit:
            break
        record_bytes = len(_encode(record))
        report["included"] += 1
        report["omitted"] -= 1
        # Measure changing counter widths without reencoding selected records.
        envelope = {**report, "records": []}
        commas = report["included"] - 1
        trial_bytes = len(_encode(envelope)) + selected_bytes + record_bytes + commas + 1
        if trial_bytes > budget:
            report["included"] -= 1
            report["omitted"] += 1
        else:
            report["records"].append(record)
            selected_bytes += record_bytes
    return report


def _read_body(stream):
    binary = getattr(stream, "buffer", None)
    if binary is not None:
        data = binary.read(MAX_BODY_BYTES + 1)
        if len(data) > MAX_BODY_BYTES:
            raise StoreError("Body exceeds its UTF-8 byte limit.")
        try:
            return data.decode("utf-8")
        except UnicodeError:
            raise StoreError("Body must be valid UTF-8.") from None
    # StringIO fallback for programmatic callers.
    return stream.read(MAX_BODY_BYTES + 1)


def _selection_options(parser, *, query=False):
    if query:
        parser.add_argument("--query", help="Case-insensitive literal text filter")
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--limit", type=int, default=20)


def _write_options(parser):
    parser.add_argument("--kind", choices=KINDS, required=True)
    parser.add_argument("--title", required=True, help="Short nonsecret title")
    parser.add_argument("--stdin", action="store_true", required=True,
                        help="Read the note body explicitly from standard input")


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--project", default=".", help="Existing project directory (before subcommand)")
    commands = parser.add_subparsers(dest="command", required=True)
    _write_options(commands.add_parser("add", help="Add an explicit user-authored record"))
    edit = commands.add_parser("replace", help="Replace the kind, title and body of one record")
    edit.add_argument("id")
    _write_options(edit)
    commands.add_parser("forget", help="Delete one record from the active store").add_argument("id")
    commands.add_parser("show", help="Read one full record").add_argument("id")
    _selection_options(commands.add_parser("list", help="List record summaries"))
    search = commands.add_parser("search", help="Search title and body using literal text")
    search.add_argument("query")
    _selection_options(search)
    export = commands.add_parser("context", help="Explicitly export a bounded context selection")
    _selection_options(export, query=True)
    export.add_argument("--budget", type=int, default=DEFAULT_CONTEXT_BYTES,
                        help="Maximum ASCII JSON bytes including final newline")
    args = parser.parse_args(argv)
    try:
        if args.command == "add":
            result = add(args.project, args.kind, args.title, _read_body(sys.stdin))
        elif args.command == "replace":
            result = replace(args.project, args.id, args.kind, args.title, _read_body(sys.stdin))
        elif args.command == "forget":
            result = forget(args.project, args.id)
        elif args.command == "show":
            result = show(args.project, args.id)
        elif args.command in {"list", "search"}:
            result = list_records(args.project, query=getattr(args, "query", None),
                                  kind=args.kind, limit=args.limit)
        else:
            result = context(args.project, query=args.query, kind=args.kind,
                             limit=args.limit, budget=args.budget)
    except StoreError as exc:
        print("Memory: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, UnicodeError, RuntimeError, TypeError):
        print("Memory: could not access the local store.", file=sys.stderr)
        return 2
    # Explicit ASCII/LF output keeps the context budget exact on Windows.
    output = _encode(result) + "\n"
    binary = getattr(sys.stdout, "buffer", None)
    if binary is None:
        sys.stdout.write(output)
    else:
        binary.write(output.encode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
