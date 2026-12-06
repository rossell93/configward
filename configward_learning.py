"""Use explicitly recorded, locally verified trailing-comma repairs to inform later reviews."""

import argparse
import re
import sqlite3
import sys

import configward_heal as heal
import configward_memory as memory
import configward_quality_gate as gate
import configward_workflow as workflow


MAX_EXAMPLES = 512
KINDS = ("json", "gemini")
_SHA256 = re.compile(r"[0-9a-f]{64}")


class LearningError(ValueError):
    """A learning error that may be displayed without exposing project data."""


def _inputs(project, source, destination):
    root = memory._project_path(project)
    original, target, kind = heal._paths(source, destination)
    if not original.is_relative_to(root):
        raise LearningError("Select a source configuration inside the chosen project.")
    return root, original, target, kind


def _examples(connection):
    """Read at most one bounded set of fingerprints from the optional v1 table."""
    examples = {kind: set() for kind in KINDS}
    if connection is None:
        return examples
    table = connection.execute(
        "SELECT type FROM sqlite_schema WHERE name = 'learning_repairs_v1'"
    ).fetchone()
    if table is None:
        return examples
    if table[0] != "table":
        raise LearningError("Unrecognized repair history table.")
    rows = connection.execute(
        "SELECT kind, source_sha256 FROM learning_repairs_v1 LIMIT ?", (MAX_EXAMPLES + 1,)
    )
    for index, (kind, fingerprint) in enumerate(rows):
        if (index >= MAX_EXAMPLES or kind not in examples or
                not isinstance(fingerprint, str) or not _SHA256.fullmatch(fingerprint) or
                fingerprint in examples[kind]):
            raise LearningError("Invalid or oversized repair history.")
        examples[kind].add(fingerprint)
    return examples


def record(project, source, destination, *, approval):
    """Reverify a copy and keep the latest distinct examples in insertion order."""
    root, original, target, kind = _inputs(project, source, destination)
    result = heal.verify(original, target, approval=approval)
    fingerprint = result["source_sha256"]
    # _connect holds BEGIN IMMEDIATE through lookup, oldest-entry eviction and insert.
    with memory._connect(root, write=True, create=True) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS learning_repairs_v1 (
                id INTEGER PRIMARY KEY,
                kind TEXT NOT NULL CHECK(kind IN ('json','gemini')),
                source_sha256 TEXT NOT NULL CHECK(length(source_sha256) = 64),
                UNIQUE(kind, source_sha256)
            )
        """)
        examples = _examples(connection)
        if fingerprint in examples[kind]:
            status = "already-recorded"
        else:
            if sum(map(len, examples.values())) >= MAX_EXAMPLES:
                connection.execute(
                    "DELETE FROM learning_repairs_v1 "
                    "WHERE id = (SELECT MIN(id) FROM learning_repairs_v1)"
                )
            connection.execute(
                "INSERT INTO learning_repairs_v1 (kind, source_sha256) VALUES (?, ?)",
                (kind, fingerprint),
            )
            status = "recorded"
        count = connection.execute(
            "SELECT COUNT(*) FROM learning_repairs_v1 WHERE kind = ?", (kind,)
        ).fetchone()[0]
    return {"status": status, "kind": kind, "verified_examples": count}


def history(project):
    """Summarize distinct verified inputs per configuration kind without reading memory notes."""
    with memory._connect(project) as connection:
        examples = _examples(connection)
    by_kind = {kind: len(values) for kind, values in examples.items()}
    return {"total": sum(by_kind.values()), "by_kind": by_kind}


def recommend(project, source, destination):
    """Check the current candidate before consulting this project's repair history."""
    root, original, target, kind = _inputs(project, source, destination)
    preview = heal.preview(original, target)
    preview_status = preview["status"]
    count = 0
    if preview_status != "ready-for-review":
        status = "no-match"
        guidance = ("This configuration needs no supported repair." if preview_status == "no-repair-needed"
                    else "Review the current Self-Healing preview for the reason this repair is blocked.")
    else:
        count = history(root)["by_kind"][kind]
        if count == 0:
            status = "no-history"
            guidance = "This project has no verified examples of this repair for this configuration kind."
        elif count == 1:
            status = "previously-verified"
            guidance = "One distinct input of this configuration kind had a verified trailing-comma repair."
        else:
            status = "recurring"
            guidance = ("Multiple distinct inputs of this configuration kind needed trailing-comma removal. "
                        "Check how the configuration is generated for a recurring extra comma.")
        guidance += " Review a fresh configward_heal preview before approving a separate repaired copy."
    return {"status": status, "preview_status": preview_status, "kind": kind,
            "verified_examples": count, "guidance": guidance}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=".", help="Project containing the source configuration")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("history", help="Summarize verified examples for this project")
    record_command = commands.add_parser("record", help="Verify a selected repaired copy and count its input once")
    recommend_command = commands.add_parser("recommend", help="Compare a live repair preview with this project's history")
    for command in (record_command, recommend_command):
        command.add_argument("source", help="Selected source configuration inside the project")
        command.add_argument("destination", help="Separate copy path for the Self-Healing preview")
    record_command.add_argument("--approve", required=True, help="Reviewed Self-Healing preview digest")
    args = parser.parse_args(argv)
    try:
        if args.command == "record":
            report = record(args.project, args.source, args.destination, approval=args.approve)
        elif args.command == "recommend":
            report = recommend(args.project, args.source, args.destination)
        else:
            report = history(args.project)
        workflow._write_json(report)
    except (LearningError, heal.RepairError, gate.GateError, memory.StoreError) as error:
        print("Learning: " + str(error), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, ValueError, RuntimeError, TypeError):
        print("Learning: could not process the selected configuration, copy or local store.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
