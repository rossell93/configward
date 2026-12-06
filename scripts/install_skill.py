"""Preview or explicitly install the bundled ConfigWard skill in one project."""

import argparse
import hashlib
import json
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="Existing trusted project directory")
    parser.add_argument("--client", choices=tuple(CLIENTS), required=True)
    parser.add_argument("--apply", action="store_true", help="Create the new skill; default is preview only")
    args = parser.parse_args(argv)
    try:
        report = install(args.project, args.client, apply=args.apply)
    except (InstallError, OSError, RuntimeError):
        exc = sys.exc_info()[1]
        print("Skill installer: " + (str(exc) if isinstance(exc, InstallError) else "Could not access the selected local paths."), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
