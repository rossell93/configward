"""Save and resolve an explicit, reviewed ConfigWard environment selection."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import sysconfig


SOURCE = Path(__file__).resolve().parents[1]
# Load the trusted adjacent checker, including when invoked with python -I.
CHECKER = runpy.run_path(str(SOURCE / "scripts/check_engine.py"))
FORMAT = "configward-engine-selection-v1"
MAX_RECORD_BYTES = 16_384
FIELDS = {"format", "environment", "launcher", "python_minor", "payload_sha256",
          "launcher_sha256", "venv_config_sha256", "approval_sha256"}
DIGEST = re.compile(r"[0-9a-f]{64}\Z")


class SelectionError(ValueError):
    """The selected environment or record cannot be verified."""


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _serialize(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":")).encode("ascii")


def _approval(receipt):
    return _digest(_serialize({k: v for k, v in receipt.items() if k != "approval_sha256"}))


def _within(root, path):
    # Inspect the directory chain beneath the explicit environment, not its
    # interpreter. Normal venv interpreter symlinks are outside this scope.
    if not path.is_relative_to(root):
        raise SelectionError("Unsupported environment layout.")
    parent = root
    for part in path.relative_to(root).parts:
        if part == "..":
            raise SelectionError("Unsupported environment layout.")
        parent = parent / part
        CHECKER["_directory"](parent, required=True)


def preview(environment, *, source=SOURCE):
    """Compare a trusted local venv and return a reviewable selection record."""
    env = Path(environment).expanduser().absolute()
    CHECKER["_directory"](env, required=True)
    env = env.resolve(strict=True)
    site = Path(sysconfig.get_path("purelib", scheme="venv",
                                 vars={"base": str(env), "platbase": str(env)}))
    launcher = env / ("Scripts/configward.exe" if os.name == "nt" else "bin/configward")
    _within(env, site)
    _within(env, launcher.parent)
    config = CHECKER["_read_regular"](env / "pyvenv.cfg", max_bytes=MAX_RECORD_BYTES)
    command = CHECKER["_read_regular"](launcher)
    if not config or not command or (os.name != "nt" and not os.access(launcher, os.X_OK)):
        raise SelectionError("The selected environment lacks a usable local launcher or venv configuration.")
    report = CHECKER["compare"](site, source=source)
    if report["status"] != "exact":
        raise SelectionError("The environment does not match the reviewed core payload.")
    receipt = {"format": FORMAT, "environment": str(env), "launcher": str(launcher),
               "python_minor": f"{sys.version_info.major}.{sys.version_info.minor}",
               "payload_sha256": report["actual_sha256"], "launcher_sha256": _digest(command),
               "venv_config_sha256": _digest(config)}
    receipt["approval_sha256"] = _approval(receipt)
    return receipt


def save(environment, record, *, approve, source=SOURCE):
    """Save only a newly reviewed record; never overwrite another selection."""
    receipt = preview(environment, source=source)
    if approve != receipt["approval_sha256"]:
        raise SelectionError("The review digest is stale or incorrect; preview again.")
    path = Path(record).expanduser().absolute()
    path = path.parent.resolve(strict=True) / path.name
    if path.is_relative_to(Path(receipt["environment"])):
        raise SelectionError("Save the selection outside the selected environment.")
    data = _serialize(receipt) + b"\n"
    if len(data) > MAX_RECORD_BYTES:
        raise SelectionError("Selection record exceeds its byte limit.")
    try:
        # Exclusive creation preserves any earlier record (including a link).
        with path.open("xb") as stream:
            stream.write(data)
    except FileExistsError:
        raise SelectionError("Selection record already exists; choose a new path.") from None
    return receipt


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SelectionError("Duplicate selection record field.")
        result[key] = value
    return result


def resolve(record, *, source=SOURCE):
    """Resolve an earlier selection only if the reviewed bytes still match."""
    data = CHECKER["_read_regular"](Path(record).expanduser().absolute(), max_bytes=MAX_RECORD_BYTES)
    if data is None:
        raise SelectionError("Selection record is missing.")
    try:
        receipt = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object)
    except (ValueError, RecursionError):
        raise SelectionError("Invalid selection record.") from None
    if (not isinstance(receipt, dict) or set(receipt) != FIELDS
            or any(not isinstance(value, str) or not value or "\0" in value for value in receipt.values())
            or receipt["format"] != FORMAT
            or not Path(receipt["environment"]).is_absolute()
            or not Path(receipt["launcher"]).is_absolute()
            or receipt["python_minor"] != f"{sys.version_info.major}.{sys.version_info.minor}"
            or any(not DIGEST.fullmatch(receipt[key]) for key in FIELDS if key.endswith("_sha256"))
            or receipt["approval_sha256"] != _approval(receipt)):
        raise SelectionError("Invalid or unsupported selection record.")
    fresh = preview(receipt["environment"], source=source)
    if fresh != receipt:
        raise SelectionError("The selected environment has changed; review it again.")
    return fresh


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE,
                        help="Explicit trusted source directory for the selected revision")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview").add_argument("environment", type=Path)
    saved = commands.add_parser("save")
    saved.add_argument("environment", type=Path)
    saved.add_argument("record", type=Path)
    saved.add_argument("--approve", required=True, help="Digest from a reviewed preview")
    commands.add_parser("resolve").add_argument("record", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "preview":
            result = preview(args.environment, source=args.source)
        elif args.command == "save":
            result = save(args.environment, args.record, approve=args.approve, source=args.source)
        else:
            result = resolve(args.record, source=args.source)
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"ConfigWard engine selection: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
