"""Opt-in, backup-preserving ConfigWard project skill update and one-shot rollback.

Works only on an explicitly selected Codex or Claude project skill. It does
not install or update ChatGPT skills, run an agent, or contact a network.
The caller must trust both reviewed sources and stable local directories.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sys


HERE = Path(__file__).resolve().parent
INSTALLER = runpy.run_path(str(HERE / "install_skill.py"))
PLANNER = runpy.run_path(str(HERE / "plan_skill_update.py"))
FORMAT = "configward-skill-update-record-v1"
BACKUPS = ".configward-skill-backups"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
MAX_RECORD = 8192


class UpdateError(ValueError):
    """The selected skill transaction is not safe to proceed."""


def _serialized(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":")).encode("ascii")


def _digest(value):
    return hashlib.sha256(_serialized(value)).hexdigest()


def _info(path):
    return INSTALLER["_info"](path)


def _paths(project, client, backup_name):
    if client not in INSTALLER["CLIENTS"] or not NAME.fullmatch(backup_name):
        raise UpdateError("Choose a supported client and a simple unique backup name.")
    selected = Path(project).absolute()
    INSTALLER["_directory"](selected, required=True)
    root = selected.resolve(strict=True)
    target = root / INSTALLER["CLIENTS"][client] / "skills" / "configward"
    for directory in (target.parent.parent, target.parent, target):
        INSTALLER["_directory"](directory, required=True)
    backups = root / BACKUPS
    INSTALLER["_directory"](backups, required=False)
    return root, target, backups, backups / backup_name


def _identity(root, target, backup, client, old_hash, new_hash):
    return {
        "format": FORMAT,
        "project": str(root),
        "client": client,
        "target": str(target),
        "backup": str(backup),
        "previous_payload_sha256": old_hash,
        "next_payload_sha256": new_hash,
    }


def _approval(identity, operation):
    return _digest({**identity, "operation": operation})


def _sources(old_source, new_source, target, backups):
    for source in (old_source, new_source):
        path = Path(source).absolute()
        if path.is_relative_to(target) or path.is_relative_to(backups):
            raise UpdateError("Reviewed sources must be independent of the installed skill and backups.")
    old_bundle = INSTALLER["_bundle"](old_source)
    new_bundle = INSTALLER["_bundle"](new_source)
    return old_bundle, new_bundle


def _extras(folder):
    expected_top = set(INSTALLER["DIRECTORIES"]) | {
        path for path in INSTALLER["FILES"] if "/" not in path}
    extras = INSTALLER["_extra_entries"](folder, expected_top)
    for name in INSTALLER["DIRECTORIES"]:
        expected = {Path(p).name for p in INSTALLER["FILES"]
                    if Path(p).parent.as_posix() == name}
        extras.extend(name + "/" + p for p in INSTALLER["_extra_entries"](
            folder / name, expected))
    return extras


def _exact_tree(folder, bundle):
    try:
        actual = INSTALLER["_bundle"](folder)
        return actual == bundle and not _extras(folder)
    except (ValueError, OSError):
        return False


def _read_record(path):
    info = _info(path)
    if (info is None or not stat.S_ISREG(info.st_mode) or
            INSTALLER["_linked"](info) or info.st_nlink != 1 or
            info.st_size > MAX_RECORD):
        raise UpdateError("Missing or unsafe backup record.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_RECORD + 1)
    if len(raw) > MAX_RECORD:
        raise UpdateError("Oversized backup record.")

    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise UpdateError("Duplicate backup record field.")
            obj[key] = value
        return obj

    try:
        result = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, UnicodeError, RecursionError):
        raise UpdateError("Invalid backup record.") from None
    if (not isinstance(result, dict) or set(result) != {
            "format", "project", "client", "target", "backup",
            "previous_payload_sha256", "next_payload_sha256", "state"} or
            any(not isinstance(x, str) or not x for x in result.values()) or
            result["format"] != FORMAT or
            result["state"] not in {"prepared", "applied", "rolled-back", "recovered"}):
        raise UpdateError("Unsupported backup record.")
    return result


def _write_record(path, value, *, first=False):
    data = _serialized(value) + b"\n"
    if len(data) > MAX_RECORD:
        raise UpdateError("Backup record is oversized.")
    if first:
        with path.open("xb") as stream:
            stream.write(data)
        return
    temporary = path.with_name("record.next.json")
    with temporary.open("xb") as stream:
        stream.write(data)
    os.replace(temporary, path)


def _write_bundle(folder, bundle):
    folder.mkdir()
    for part in INSTALLER["DIRECTORIES"]:
        (folder / part).mkdir()
    # The skill entry point is created last, after all dependencies.
    for name in INSTALLER["FILES"]:
        with (folder / name).open("xb") as stream:
            stream.write(bundle[name])


def preview_apply(project, client, backup_name, *, previous_source, next_source):
    root, target, backups, backup = _paths(project, client, backup_name)
    old_bundle, new_bundle = _sources(previous_source, next_source, target, backups)
    report = PLANNER["preview"](root, client, previous_source=previous_source,
                                next_source=next_source)
    identity = _identity(root, target, backup, client,
                         PLANNER["_fingerprint"](old_bundle),
                         PLANNER["_fingerprint"](new_bundle))
    status = report["status"]
    if _info(backup) is not None:
        status = "blocked"
    approval = _approval(identity, "apply") if status == "ready-for-review" else None
    return {**report, "format": FORMAT, "operation": "apply", "status": status,
            "backup": str(backup), "approval_sha256": approval,
            "notice": "Explicit local update only; review the digest and backups before applying. "
                      "No ChatGPT skill is installed or updated by this operation."}


def _rollback_evidence(project, client, backup_name, *, previous_source, next_source):
    root, target, backups, backup = _paths(project, client, backup_name)
    INSTALLER["_directory"](backup, required=True)
    old_bundle, new_bundle = _sources(previous_source, next_source, target, backups)
    identity = _identity(root, target, backup, client,
                         PLANNER["_fingerprint"](old_bundle),
                         PLANNER["_fingerprint"](new_bundle))
    record = _read_record(backup / "record.json")
    if record != {**identity, "state": "applied"}:
        raise UpdateError("Backup record does not match an applied update and reviewed sources.")
    previous = backup / "previous"
    old_exact = _exact_tree(previous, old_bundle)
    installed = INSTALLER["check_installation"](root, client, source=next_source)
    status = ("ready-for-review" if old_exact and installed["status"] == "exact"
              and _info(backup / "candidate") is None else "blocked")
    result = {**identity, "operation": "rollback", "status": status,
              "installed_status": installed["status"],
              "backup_status": "exact" if old_exact else "drift",
              "approval_sha256": _approval(identity, "rollback")
              if status == "ready-for-review" else None,
              "notice": "One-shot local rollback; does not execute or update any agent. "
                        "A successful rollback preserves the newer copy as backup/candidate."}
    return result, record, old_bundle, new_bundle


def preview_rollback(project, client, backup_name, *, previous_source, next_source):
    return _rollback_evidence(project, client, backup_name,
                              previous_source=previous_source,
                              next_source=next_source)[0]


def apply(project, client, backup_name, *, previous_source, next_source, approve):
    report = preview_apply(project, client, backup_name,
                           previous_source=previous_source, next_source=next_source)
    if report["status"] != "ready-for-review" or approve != report["approval_sha256"]:
        raise UpdateError("Update is not approved by the current exact preview.")
    root, target, backups, backup = _paths(project, client, backup_name)
    old_bundle, new_bundle = _sources(previous_source, next_source, target, backups)
    if (PLANNER["_fingerprint"](old_bundle) != report["previous_payload_sha256"] or
            PLANNER["_fingerprint"](new_bundle) != report["next_payload_sha256"] or
            INSTALLER["check_installation"](root, client, source=previous_source)["status"] != "exact"):
        raise UpdateError("Sources or installed skill changed since preview.")

    if _info(backups) is None:
        backups.mkdir()
    backup.mkdir()  # Exclusive new transaction; never reuse an old backup.
    # Ignore all transaction contents even when the target project has its own Git rules.
    with (backup / ".gitignore").open("xb") as stream:
        stream.write(b"*\n")
    previous, staged = backup / "previous", backup / "staged"
    moved_previous = moved_new = False
    record = _identity(root, target, backup, client,
                       report["previous_payload_sha256"], report["next_payload_sha256"])
    try:
        _write_bundle(staged, new_bundle)
        if not _exact_tree(staged, new_bundle):
            raise UpdateError("New staged skill differs from the reviewed bundle.")
        _write_record(backup / "record.json", {**record, "state": "prepared"}, first=True)
        target.rename(previous)
        moved_previous = True
        staged.rename(target)
        moved_new = True
        if not _exact_tree(target, new_bundle):
            raise UpdateError("Installed skill did not match the reviewed candidate.")
        _write_record(backup / "record.json", {**record, "state": "applied"})
    except (OSError, ValueError):
        # Best-effort recovery of this transaction's moves; do not delete data.
        try:
            if moved_new and _info(target) is not None:
                target.rename(backup / "failed_candidate")
            if moved_previous and _info(target) is None and _info(previous) is not None:
                previous.rename(target)
        except OSError:
            raise UpdateError("Update interrupted; inspect the backup before any further operation.") from None
        raise UpdateError("Update failed; existing skill restored where possible. Inspect backup.") from None
    return {**record, "state": "applied", "previous_location": str(previous)}


def rollback(project, client, backup_name, *, previous_source, next_source, approve):
    report, record, old_bundle, new_bundle = _rollback_evidence(
        project, client, backup_name,
        previous_source=previous_source, next_source=next_source)
    if report["status"] != "ready-for-review" or approve != report["approval_sha256"]:
        raise UpdateError("Rollback is not approved by the current exact preview.")
    root, target, _backups, backup = _paths(project, client, backup_name)
    previous, candidate = backup / "previous", backup / "candidate"
    moved_candidate = restored_previous = False
    try:
        # Revalidate both copies before moving either directory.
        if (not _exact_tree(previous, old_bundle) or
                INSTALLER["check_installation"](root, client,
                                               source=next_source)["status"] != "exact" or
                _info(candidate) is not None):
            raise UpdateError("Skill or backup changed before rollback.")
        target.rename(candidate)
        moved_candidate = True
        previous.rename(target)
        restored_previous = True
        if not _exact_tree(target, old_bundle):
            raise UpdateError("Restored skill does not match the reviewed previous version.")
        _write_record(backup / "record.json", {**record, "state": "rolled-back"})
    except (OSError, ValueError):
        try:
            if restored_previous and _info(target) is not None:
                target.rename(previous)
            if moved_candidate and _info(target) is None and _info(candidate) is not None:
                candidate.rename(target)
        except OSError:
            raise UpdateError("Rollback interrupted; inspect both saved copies before recovery.") from None
        raise UpdateError("Rollback failed; newer skill restored where possible. Inspect backup.") from None
    return {**record, "state": "rolled-back", "candidate_location": str(candidate)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("preview", "apply", "rollback-preview", "rollback"):
        sub = commands.add_parser(name)
        sub.add_argument("--project", required=True, type=Path)
        sub.add_argument("--client", choices=tuple(INSTALLER["CLIENTS"]), required=True)
        sub.add_argument("--backup-name", required=True)
        sub.add_argument("--previous-source", required=True, type=Path)
        sub.add_argument("--next-source", required=True, type=Path)
        if name in ("apply", "rollback"):
            sub.add_argument("--approve", required=True)
    args = parser.parse_args(argv)
    options = dict(previous_source=args.previous_source, next_source=args.next_source)
    try:
        if args.action == "preview":
            result = preview_apply(args.project, args.client, args.backup_name, **options)
        elif args.action == "apply":
            result = apply(args.project, args.client, args.backup_name,
                           approve=args.approve, **options)
        elif args.action == "rollback-preview":
            result = preview_rollback(args.project, args.client, args.backup_name, **options)
        else:
            result = rollback(args.project, args.client, args.backup_name,
                              approve=args.approve, **options)
    except (ValueError, OSError, RuntimeError) as exc:
        print("Skill update: " + (str(exc) if isinstance(exc, UpdateError)
              else "Cannot safely process the selected project, sources or backups."),
              file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 1 if result.get("status") == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
