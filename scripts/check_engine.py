"""Compare ConfigWard's core files with a reviewed source checkout, offline."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tomllib


SOURCE = Path(__file__).resolve().parents[1]
DIST = "rossellforge-configward"
DATA_PACKAGE = "configward_benchmark_data"
DATA_FILES = ("__init__.py", "corpus.json")
MODULE = re.compile(r"configward(?:_[a-z0-9_]+)?\Z")
ENGINE_ENTRY = re.compile(r"configward(?:_[a-z0-9_]+)?(?:\.py)?\Z")
MAX_MODULES = 64
MAX_FILE_BYTES = 1_000_000
MAX_DIRECTORY_ENTRIES = 8192
NOTICE = ("Read-only comparison of declared core modules and benchmark data. "
          "Fingerprints identify covered file bytes, not a Git revision or version order. "
          "No installed code, launcher or network request is executed. "
          "Does not establish import resolution, dependency or metadata integrity, "
          "native skill discovery, authenticity or security.")


class CheckError(ValueError):
    """The selected inputs cannot be compared completely."""


def _info(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def _directory(path, *, required):
    info = _info(path)
    if info is None and not required:
        return False
    if info is None or _linked(info) or not stat.S_ISDIR(info.st_mode):
        raise CheckError("Expected an existing regular directory; linked paths are refused.")
    return True


def _read_regular(path):
    info = _info(path)
    if info is None:
        return None
    if _linked(info) or not stat.S_ISREG(info.st_mode):
        raise CheckError("Expected a regular file; linked paths are refused.")
    if info.st_size > MAX_FILE_BYTES:
        raise CheckError("A resource exceeds its byte limit.")
    with path.open("rb") as stream:
        data = stream.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise CheckError("A resource exceeds its byte limit.")
    return data


def _inventory(source):
    config = _read_regular(source / "pyproject.toml")
    if config is None:
        raise CheckError("The reviewed source is missing pyproject.toml.")
    try:
        project = tomllib.loads(config.decode("utf-8"))
        settings = project["tool"]["setuptools"]
        modules = settings["py-modules"]
        valid = (project["project"]["name"] == DIST
                 and isinstance(modules, list) and 2 <= len(modules) <= MAX_MODULES
                 and all(isinstance(name, str) and MODULE.fullmatch(name) for name in modules)
                 and len(set(modules)) == len(modules)
                 and {"configward", "configward_benchmark"} <= set(modules)
                 and settings["packages"] == [DATA_PACKAGE]
                 and settings["package-data"] == {DATA_PACKAGE: ["corpus.json"]})
    except (KeyError, TypeError, ValueError, RecursionError):
        raise CheckError("Unsupported ConfigWard source inventory.") from None
    if not valid:
        raise CheckError("Unsupported ConfigWard source inventory.")
    return sorted([name + ".py" for name in modules] +
                  [DATA_PACKAGE + "/" + name for name in DATA_FILES])


def _entries(directory):
    # Inspect only immediate names, without opening or walking extra entries.
    with os.scandir(directory) as entries:
        for count, entry in enumerate(entries, 1):
            if count > MAX_DIRECTORY_ENTRIES:
                raise CheckError("A directory exceeds the inventory limit.")
            yield entry.name


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _fingerprint(rows, field):
    if any(row[field] is None for row in rows):
        return None
    # The ordered relative paths bind each hash to its location.
    payload = json.dumps([[row["path"], row[field]] for row in rows],
                         ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return _digest(payload)


def compare(site_packages, *, source=SOURCE):
    """Read only the declared payload in two explicitly selected directories."""
    source = Path(source).absolute()
    target = Path(site_packages).absolute()
    _directory(source, required=True)
    _directory(target, required=True)
    paths = _inventory(source)
    _directory(source / DATA_PACKAGE, required=True)
    data_present = _directory(target / DATA_PACKAGE, required=False)
    expected_entries = {name for name in paths if "/" not in name} | {DATA_PACKAGE}
    extras = [name for name in _entries(target)
              if ENGINE_ENTRY.fullmatch(name.casefold()) and name not in expected_entries]
    if data_present:
        extras.extend(DATA_PACKAGE + "/" + name for name in _entries(target / DATA_PACKAGE)
                      if name not in {*DATA_FILES, "__pycache__"})

    rows = []
    for name in paths:
        expected = _read_regular(source / name)
        if expected is None:
            raise CheckError("A declared source resource is missing.")
        row = {"path": name, "expected_sha256": _digest(expected),
               "actual_sha256": None, "status": "missing"}
        try:
            actual = _read_regular(target / name) if "/" not in name or data_present else None
        except (CheckError, OSError):
            row["status"] = "invalid"
        else:
            if actual is not None:
                row["actual_sha256"] = _digest(actual)
                row["status"] = "exact" if actual == expected else "changed"
        rows.append(row)
    statuses = {row["status"] for row in rows}
    if "invalid" in statuses:
        status = "incomplete"
    elif extras or statuses != {"exact"}:
        status = "drift"
    else:
        status = "exact"
    return {"format": "configward-engine-check-v1", "status": status,
            "expected_sha256": _fingerprint(rows, "expected_sha256"),
            "actual_sha256": _fingerprint(rows, "actual_sha256"),
            "files": rows, "extras": sorted(extras), "notice": NOTICE}


def main(argv=None, *, source=SOURCE):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-packages", type=Path, required=True,
                        help="Existing explicitly selected installed package directory")
    args = parser.parse_args(argv)
    try:
        report = compare(args.site_packages, source=source)
    except (CheckError, OSError, RuntimeError) as exc:
        print("ConfigWard engine check: " + (str(exc) if isinstance(exc, CheckError)
              else "Could not inspect the selected directories."), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return {"exact": 0, "drift": 1, "incomplete": 2}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
