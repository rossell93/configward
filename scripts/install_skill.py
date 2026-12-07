"""Preview, install or check the bundled ConfigWard skill in one project."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys


NAME = "configward"
LEGACY_NAME = "configward-development"
CLIENTS = {"codex": ".agents", "claude": ".claude"}
DIRECTORIES = ("references", "agents")
FILES = ("LICENSE.txt", "references/commands.md", "references/development.md",
         "agents/openai.yaml", "SKILL.md")
SOURCE = Path(__file__).resolve().parents[1] / "skills" / NAME
MAX_FILE_BYTES = 64_000
MAX_DIRECTORY_ENTRIES = 128


class InstallError(ValueError):
    """Expected installation error."""


def _info(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _directory(path, *, required):
    info = _info(path)
    if info is None and not required:
        return False
    if info is None or _linked(info) or not stat.S_ISDIR(info.st_mode):
        raise InstallError("Expected an existing regular directory; linked paths are refused.")
    return True


def _bundle(source):
    source = Path(source)
    _directory(source, required=True)
    for relative in DIRECTORIES:
        _directory(source / relative, required=True)
    result = {}
    for relative in FILES:
        path = source / relative
        info = _info(path)
        if info is None or _linked(info) or not stat.S_ISREG(info.st_mode):
            raise InstallError("A required skill resource is missing or not a regular file.")
        with path.open("rb") as stream:
            data = stream.read(MAX_FILE_BYTES + 1)
        if not data or len(data) > MAX_FILE_BYTES:
            raise InstallError("A skill resource is empty or exceeds its size limit.")
        try:
            data.decode("utf-8")
        except UnicodeError:
            raise InstallError("Skill resources must use UTF-8.") from None
        result[relative] = data
    return result


def install(project, client, *, apply=False, source=SOURCE):
    """Plan a fixed, project-scoped copy. Never overwrite an existing skill."""
    if client not in CLIENTS:
        raise InstallError("Choose codex or claude.")
    selected = Path(project).absolute()
    _directory(selected, required=True)
    root = selected.resolve(strict=True)
    bundle = _bundle(source)
    parent = root / CLIENTS[client]
    skills = parent / "skills"
    target = skills / NAME
    for directory in (parent, skills):
        _directory(directory, required=False)
    if _info(skills / LEGACY_NAME) is not None:
        raise InstallError("A legacy configward-development skill already exists. Review and back it up "
                           "outside the client's skill directories before migrating; no automatic replacement is supported.")
    if _info(target) is not None:
        raise InstallError("The target skill already exists. Review it manually; no overwrite is supported.")
    report = {
        "client": client, "mode": "installed" if apply else "preview",
        "target": target.relative_to(root).as_posix(),
        "files": [{"path": name, "bytes": len(data),
                   "sha256": hashlib.sha256(data).hexdigest()} for name, data in bundle.items()],
        "notice": "No agent, package installer, network request, hook or permission change is executed.",
    }
    if not apply:
        return report

    created_dirs, created_files = [], []
    try:
        for directory in (parent, skills, target, *(target / name for name in DIRECTORIES)):
            if directory in (parent, skills) and _directory(directory, required=False):
                continue
            # Exclusive mkdir for the new skill; never reuse an existing target.
            directory.mkdir()
            created_dirs.append(directory)
        # SKILL.md is copied last so incomplete resources are not deliberately
        # advertised as a loadable skill.
        for relative, data in bundle.items():
            path = target / relative
            with path.open("xb") as stream:
                created_files.append(path)
                stream.write(data)
    except OSError:
        # Trusted, nonconcurrently modified workspace only. Never recursively
        # delete an existing directory or any file not created by this call.
        cleanup_failed = False
        for path in reversed(created_files):
            try:
                path.unlink()
            except OSError:
                cleanup_failed = True
        for directory in reversed(created_dirs):
            try:
                directory.rmdir()
            except OSError:
                cleanup_failed = True
        message = "Could not install skill."
        if cleanup_failed:
            message += " Some newly created paths may remain; review the target manually."
        raise InstallError(message) from None
    return report


def _extra_entries(directory, expected):
    """List unexpected immediate children; never descend into them."""
    extras = []
    with os.scandir(directory) as entries:
        for count, entry in enumerate(entries, 1):
            if count > MAX_DIRECTORY_ENTRIES:
                raise InstallError("Skill directory exceeds the inventory limit.")
            if entry.name not in expected:
                extras.append(entry.name)
    return extras


def _compare_resource(path, expected, parent_present):
    row = {"expected_sha256": hashlib.sha256(expected).hexdigest(),
           "actual_sha256": None, "status": "missing"}
    info = _info(path) if parent_present else None
    if info is None:
        return row
    row["status"] = "invalid"
    if _linked(info) or not stat.S_ISREG(info.st_mode):
        return row
    with path.open("rb") as stream:
        data = stream.read(MAX_FILE_BYTES + 1)
    if not data or len(data) > MAX_FILE_BYTES:
        return row
    try:
        data.decode("utf-8")
    except UnicodeError:
        return row
    row["actual_sha256"] = hashlib.sha256(data).hexdigest()
    if data == expected:
        row["status"] = "exact"
    elif data.replace(b"\r\n", b"\n") == expected.replace(b"\r\n", b"\n"):
        row["status"] = "line-endings-only"
    else:
        row["status"] = "changed"
    return row


def check_installation(project, client, *, source=SOURCE):
    """Compare only the selected client's skill with the reviewed source bundle."""
    if client not in CLIENTS:
        raise InstallError("Choose codex or claude.")
    selected = Path(project).absolute()
    _directory(selected, required=True)
    root = selected.resolve(strict=True)
    bundle = _bundle(source)
    parent = root / CLIENTS[client]
    skills = parent / "skills"
    target = skills / NAME
    skills_present = all(_directory(path, required=False) for path in (parent, skills))
    legacy_present = skills_present and _info(skills / LEGACY_NAME) is not None
    target_present = skills_present and _directory(target, required=False)
    present = {".": target_present}
    extras = []
    if target_present:
        extras.extend(_extra_entries(target, set(DIRECTORIES) |
                                     {name for name in FILES if "/" not in name}))
    for name in DIRECTORIES:
        present[name] = target_present and _directory(target / name, required=False)
        if present[name]:
            expected = {Path(relative).name for relative in FILES
                        if Path(relative).parent.as_posix() == name}
            extras.extend(name + "/" + extra for extra in _extra_entries(target / name, expected))
    rows = [{"path": name, **_compare_resource(target / name, data,
                                              present[Path(name).parent.as_posix()])}
            for name, data in bundle.items()]
    statuses = {row["status"] for row in rows}
    if "invalid" in statuses:
        status = "incomplete"
    elif legacy_present or extras or statuses & {"missing", "changed"}:
        status = "drift"
    elif "line-endings-only" in statuses:
        status = "line-endings-only"
    else:
        status = "exact"
    return {
        "client": client, "mode": "check", "target": target.relative_to(root).as_posix(),
        "status": status, "files": rows, "legacy_present": legacy_present,
        "extras": sorted(extras),
        "notice": "Read-only comparison; does not establish native discovery or agent behavior.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="Existing trusted project directory")
    parser.add_argument("--client", choices=tuple(CLIENTS), required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Create the new skill; default is preview only")
    mode.add_argument("--check", action="store_true", help="Compare an existing skill without writing")
    args = parser.parse_args(argv)
    try:
        if args.check:
            report = check_installation(args.project, args.client)
        else:
            report = install(args.project, args.client, apply=args.apply)
    except (InstallError, OSError, RuntimeError):
        exc = sys.exc_info()[1]
        print("Skill installer: " + (str(exc) if isinstance(exc, InstallError) else "Could not access the selected local paths."), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2))
    if args.check:
        return {"exact": 0, "line-endings-only": 0, "drift": 1, "incomplete": 2}[report["status"]]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
