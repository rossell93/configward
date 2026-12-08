"""Inspect and explicitly restore a skill after an interrupted ConfigWard update.

Only a missing installed directory, a verified old backup and an intact
staged candidate are eligible for automatic restoration. No untrusted agent
code is executed. Other interrupted states require human inspection.
"""

import argparse
import json
from pathlib import Path
import runpy
import sys


HERE = Path(__file__).resolve().parent
UPDATER = runpy.run_path(str(HERE / "update_skill.py"))
INSTALLER = UPDATER["INSTALLER"]
PLANNER = UPDATER["PLANNER"]
FORMAT = "configward-skill-recovery-v1"


class RecoveryError(ValueError):
    """The selected transaction is not safely recoverable."""


def _paths(project, client, backup_name):
    if (client not in INSTALLER["CLIENTS"] or
            not UPDATER["NAME"].fullmatch(backup_name)):
        raise RecoveryError("Select a supported client and valid backup name.")
    selected = Path(project).absolute()
    INSTALLER["_directory"](selected, required=True)
    root = selected.resolve(strict=True)
    client_dir = root / INSTALLER["CLIENTS"][client]
    skills = client_dir / "skills"
    for folder in (client_dir, skills):
        INSTALLER["_directory"](folder, required=True)
    target = skills / INSTALLER["NAME"]
    if UPDATER["_info"](target) is not None:
        INSTALLER["_directory"](target, required=True)
    backups = root / UPDATER["BACKUPS"]
    INSTALLER["_directory"](backups, required=True)
    backup = backups / backup_name
    INSTALLER["_directory"](backup, required=True)
    return root, target, backups, backup


def _match(path, bundle):
    if UPDATER["_info"](path) is None:
        return "missing"
    return "exact" if UPDATER["_exact_tree"](path, bundle) else "other"


def inspect(project, client, backup_name, *, previous_source, next_source):
    """Read-only classification of a recorded skill update transaction."""
    root, target, backups, backup = _paths(project, client, backup_name)
    previous_bundle, next_bundle = UPDATER["_sources"](
        previous_source, next_source, target, backups)
    previous_digest = PLANNER["_fingerprint"](previous_bundle)
    next_digest = PLANNER["_fingerprint"](next_bundle)
    identity = UPDATER["_identity"](
        root, target, backup, client, previous_digest, next_digest)
    record = UPDATER["_read_record"](backup / "record.json")
    if record != {**identity, "state": record["state"]}:
        raise RecoveryError("The record does not match these reviewed sources and paths.")

    state = record["state"]
    installed = "missing" if UPDATER["_info"](target) is None else (
        "previous" if UPDATER["_exact_tree"](target, previous_bundle) else
        "next" if UPDATER["_exact_tree"](target, next_bundle) else "other")
    previous = _match(backup / "previous", previous_bundle)
    staged = _match(backup / "staged", next_bundle)
    candidate = _match(backup / "candidate", next_bundle)
    temporary_record = UPDATER["_info"](backup / "record.next.json")
    failed_candidate = UPDATER["_info"](backup / "failed_candidate")

    expected = temporary_record is None and failed_candidate is None
    if (expected and state == "prepared" and installed == "missing" and
            previous == "exact" and staged == "exact" and candidate == "missing"):
        status = "restore-available"
    elif (expected and state == "recovered" and installed == "previous" and
          previous == "missing" and staged == "exact" and candidate == "missing"):
        status = "restored"
    elif (expected and state == "applied" and installed == "next" and
          previous == "exact" and staged == "missing" and candidate == "missing"):
        status = "applied"
    elif (expected and state == "rolled-back" and installed == "previous" and
          previous == "missing" and staged == "missing" and candidate == "exact"):
        status = "rolled-back"
    elif (expected and state == "prepared" and installed == "previous" and
          previous == "missing" and staged == "exact" and candidate == "missing"):
        status = "previous-live-manual-review"
    else:
        status = "manual-review"

    approval = (UPDATER["_approval"](identity, "restore-interrupted-apply")
                if status == "restore-available" else None)
    return {
        "format": FORMAT,
        "client": client,
        "target": (target.relative_to(root)).as_posix(),
        "backup_name": backup_name,
        "transaction_state": state,
        "installed": installed,
        "previous": previous,
        "staged": staged,
        "candidate": candidate,
        "status": status,
        "approval_sha256": approval,
        "notice": (
            "Read-only inspection. Restore is permitted only for an absent "
            "project-local installed skill with exact reviewed previous and "
            "staged copies and an unchanged prepared transaction record. "
            "Any other state needs manual review. A digest is not a signature "
            "or a filesystem lock. This does not install a ChatGPT skill or "
            "prove native agent discovery. Trust and stabilize project paths."
        ),
    }


def restore(project, client, backup_name, *, previous_source, next_source, approve):
    """Explicitly restore the saved old skill; never delete staged content."""
    report = inspect(project, client, backup_name,
                     previous_source=previous_source, next_source=next_source)
    if report["status"] != "restore-available" or approve != report["approval_sha256"]:
        raise RecoveryError("Recovery requires the current eligible preview digest.")

    root, target, backups, backup = _paths(project, client, backup_name)
    old_bundle, new_bundle = UPDATER["_sources"](
        previous_source, next_source, target, backups)
    record = UPDATER["_read_record"](backup / "record.json")
    identity = UPDATER["_identity"](
        root, target, backup, client, PLANNER["_fingerprint"](old_bundle),
        PLANNER["_fingerprint"](new_bundle))
    # Recheck every condition just before the only directory move.
    if (approve != UPDATER["_approval"](identity, "restore-interrupted-apply") or
            record != {**identity, "state": "prepared"} or
            UPDATER["_info"](target) is not None or
            not UPDATER["_exact_tree"](backup / "previous", old_bundle) or
            not UPDATER["_exact_tree"](backup / "staged", new_bundle) or
            UPDATER["_info"](backup / "candidate") is not None or
            UPDATER["_info"](backup / "record.next.json") is not None or
            UPDATER["_info"](backup / "failed_candidate") is not None):
        raise RecoveryError("The backup or installed skill changed before restoration.")

    try:
        (backup / "previous").rename(target)
    except OSError:
        raise RecoveryError("Could not restore the previous skill; inspect both paths.") from None
    # A crash here leaves the old skill live, staged new copy untouched, and
    # a prepared record that the inspector flags for manual review.
    if not UPDATER["_exact_tree"](target, old_bundle):
        raise RecoveryError("Previous skill restored to its path but its contents need review.")
    try:
        UPDATER["_write_record"](backup / "record.json",
                                 {**identity, "state": "recovered"})
    except (OSError, ValueError):
        raise RecoveryError(
            "Previous skill is live, but the recovery record was not updated; "
            "inspect manually before another operation.") from None
    return inspect(project, client, backup_name,
                   previous_source=previous_source, next_source=next_source)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("inspect", "restore"):
        command = commands.add_parser(name)
        command.add_argument("--project", required=True, type=Path)
        command.add_argument("--client", choices=tuple(INSTALLER["CLIENTS"]),
                             required=True)
        command.add_argument("--backup-name", required=True)
        command.add_argument("--previous-source", required=True, type=Path)
        command.add_argument("--next-source", required=True, type=Path)
        if name == "restore":
            command.add_argument("--approve", required=True)
    args = parser.parse_args(argv)
    options = dict(previous_source=args.previous_source, next_source=args.next_source)
    try:
        if args.action == "inspect":
            result = inspect(args.project, args.client, args.backup_name, **options)
        else:
            result = restore(args.project, args.client, args.backup_name,
                             approve=args.approve, **options)
    except (OSError, ValueError, RuntimeError) as exc:
        print("Skill recovery: " + (str(exc) if isinstance(exc, RecoveryError)
              else "Cannot safely inspect the selected transaction."),
              file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0 if result["status"] in {
        "restore-available", "restored", "applied", "rolled-back"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
