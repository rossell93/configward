"""Compare ConfigWard's core files with a reviewed source checkout, offline."""

import argparse
import base64
import configparser
import csv
from email.parser import BytesHeaderParser
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tomllib
import zipfile
import zlib


SOURCE = Path(__file__).resolve().parents[1]
DIST = "rossellforge-configward"
DATA_PACKAGE = "configward_benchmark_data"
DATA_FILES = ("__init__.py", "corpus.json")
MODULE = re.compile(r"configward(?:_[a-z0-9_]+)?\Z")
ENGINE_ENTRY = re.compile(r"configward(?:_[a-z0-9_]+)?(?:\.py)?\Z")
MAX_MODULES = 64
MAX_FILE_BYTES = 1_000_000
MAX_DIRECTORY_ENTRIES = 8192
MAX_WHEEL_BYTES = 16_000_000
MAX_WHEEL_ENTRIES = 128
WHEEL_NAME = re.compile(r"rossellforge_configward-([A-Za-z0-9][A-Za-z0-9_.]*)-py3-none-any\.whl")
WHEEL_REQUIRED_METADATA = ("METADATA", "WHEEL", "RECORD", "entry_points.txt")
WHEEL_OPTIONAL_METADATA = ("top_level.txt", "LICENSE", "licenses/LICENSE")
WHEEL_NOTICE = ("Read-only wheel preflight; the supplied archive digest must come from a trusted review. "
                "Compares declared engine bytes and supported archive layout without extracting or executing. "
                "Exact results also check RECORD, distribution identity, pure-Python tags and declared console entry points. "
                "Does not authenticate the archive, validate all metadata or dependencies, "
                "prove installability or authorize installation.")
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


def _read_regular(path, *, max_bytes=MAX_FILE_BYTES):
    info = _info(path)
    if info is None:
        return None
    if _linked(info) or not stat.S_ISREG(info.st_mode):
        raise CheckError("Expected a regular file; linked paths are refused.")
    if info.st_size > max_bytes:
        raise CheckError("A resource exceeds its byte limit.")
    with path.open("rb") as stream:
        data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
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

    return _compare_payload(source, paths, extras,
                            lambda name: _read_regular(target / name)
                            if "/" not in name or data_present else None)


def _compare_payload(source, paths, extras, read_actual):
    rows = []
    for name in paths:
        expected = _read_regular(source / name)
        if expected is None:
            raise CheckError("A declared source resource is missing.")
        row = {"path": name, "expected_sha256": _digest(expected),
               "actual_sha256": None, "status": "missing"}
        try:
            actual = read_actual(name)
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



def _verify_wheel_integrity(source, prefix, version, members, read_actual):
    """Verify the bounded supported layout, without treating RECORD as a signature."""
    record_name = prefix + "RECORD"
    try:
        record = read_actual(record_name).decode("utf-8")
        rows = csv.reader(io.StringIO(record, newline=""), strict=True)
        seen = set()
        for count, row in enumerate(rows, 1):
            if count > MAX_WHEEL_ENTRIES or len(row) != 3:
                raise CheckError("Invalid wheel RECORD row.")
            name, digest, size = row
            if name in seen or name not in members:
                raise CheckError("Wheel RECORD contains duplicate or unexpected paths.")
            seen.add(name)
            if name == record_name:
                if digest or size:
                    raise CheckError("Wheel RECORD must leave its own hash and size empty.")
                continue
            data = read_actual(name)
            expected = "sha256=" + base64.urlsafe_b64encode(
                hashlib.sha256(data).digest()).decode("ascii").rstrip("=")
            if digest != expected or size != str(len(data)):
                raise CheckError("Wheel RECORD hash or size differs from the member bytes.")
        if seen != set(members):
            raise CheckError("Wheel RECORD does not cover every archive member.")

        metadata = BytesHeaderParser().parsebytes(read_actual(prefix + "METADATA"))
        wheel = BytesHeaderParser().parsebytes(read_actual(prefix + "WHEEL"))
        if (metadata.defects or wheel.defects or metadata.get_all("Name") != [DIST]
                or metadata.get_all("Version") != [version]
                or wheel.get_all("Wheel-Version") != ["1.0"]
                or wheel.get_all("Root-Is-Purelib") != ["true"]
                or wheel.get_all("Tag") != ["py3-none-any"]):
            raise CheckError("Wheel identity or pure-Python metadata differs from the supported layout.")

        config = tomllib.loads(_read_regular(source / "pyproject.toml").decode("utf-8"))
        expected_scripts = config["project"]["scripts"]
        entry_points = configparser.ConfigParser(interpolation=None, strict=True,
                                                 delimiters=("=",), empty_lines_in_values=False)
        entry_points.optionxform = str
        entry_points.read_string(read_actual(prefix + "entry_points.txt").decode("utf-8"))
        if (not isinstance(expected_scripts, dict) or not expected_scripts
                or entry_points.defaults() or entry_points.sections() != ["console_scripts"]
                or dict(entry_points["console_scripts"]) != expected_scripts):
            raise CheckError("Wheel console entry points differ from the reviewed source.")
    except (csv.Error, configparser.Error, KeyError, TypeError, UnicodeError) as exc:
        raise CheckError("Could not verify wheel RECORD or supported metadata.") from exc


def compare_wheel(wheel_path, *, sha256, source=SOURCE):
    """Check a digest-pinned, pure-Python ConfigWard wheel before installation."""
    if not isinstance(sha256, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", sha256):
        raise CheckError("Provide the reviewed wheel's 64-digit SHA-256 digest.")
    path = Path(wheel_path).absolute()
    name = WHEEL_NAME.fullmatch(path.name)
    if name is None:
        raise CheckError("Expected a ConfigWard py3-none-any wheel with its original filename.")
    archive = _read_regular(path, max_bytes=MAX_WHEEL_BYTES)
    if archive is None:
        raise CheckError("The selected wheel is missing.")
    digest = _digest(archive)
    if digest != sha256.lower():
        raise CheckError("Wheel SHA-256 differs from the reviewed digest.")
    source = Path(source).absolute()
    _directory(source, required=True)
    paths = _inventory(source)
    _directory(source / DATA_PACKAGE, required=True)
    prefix = "rossellforge_configward-" + name.group(1) + ".dist-info/"
    required = {prefix + item for item in WHEEL_REQUIRED_METADATA}
    metadata = required | {prefix + item for item in WHEEL_OPTIONAL_METADATA}
    try:
        # The digest and the ZIP inspection use the same bounded byte snapshot.
        with zipfile.ZipFile(io.BytesIO(archive)) as wheel:
            entries = wheel.infolist()
            if len(entries) > MAX_WHEEL_ENTRIES:
                raise CheckError("Wheel exceeds the entry limit.")
            members, folded = {}, set()
            for entry in entries:
                member = entry.filename
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if (entry.orig_filename != member
                        or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", member)
                        or any(part in {".", ".."} for part in member.split("/"))
                        or member.casefold() in folded
                        or mode not in (0, stat.S_IFREG) or entry.is_dir()
                        or entry.flag_bits & 1
                        or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                        or entry.file_size > MAX_FILE_BYTES):
                    raise CheckError("Unsafe, ambiguous, oversized or unsupported wheel member.")
                members[member] = entry
                folded.add(member.casefold())
            if not required <= members.keys():
                raise CheckError("Wheel is missing its expected metadata layout.")
            extras = sorted(members.keys() - set(paths) - metadata)

            def read_actual(relative):
                entry = members.get(relative)
                if entry is None:
                    return None
                with wheel.open(entry) as stream:
                    data = stream.read(MAX_FILE_BYTES + 1)
                if len(data) > MAX_FILE_BYTES or len(data) != entry.file_size:
                    raise CheckError("Wheel member size differs from its declared size.")
                return data

            report = _compare_payload(source, paths, extras, read_actual)
            verified = report["status"] == "exact"
            if verified:
                _verify_wheel_integrity(source, prefix, name.group(1), members, read_actual)
    except (zipfile.BadZipFile, zlib.error, EOFError, UnicodeError, RuntimeError) as exc:
        raise CheckError("Could not read the supported wheel archive.") from exc
    report.update(mode="wheel", archive_sha256=digest, notice=WHEEL_NOTICE,
                  record_verified=verified, entry_points_verified=verified)
    return report


def main(argv=None, *, source=SOURCE):
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--site-packages", type=Path,
                        help="Existing explicitly selected installed package directory")
    target.add_argument("--wheel", type=Path, help="Reviewed local pure-Python wheel")
    parser.add_argument("--sha256", help="Required reviewed archive digest for --wheel")
    args = parser.parse_args(argv)
    if (args.wheel is None) != (args.sha256 is None):
        parser.error("--wheel and --sha256 must be supplied together.")
    try:
        report = (compare_wheel(args.wheel, sha256=args.sha256, source=source)
                  if args.wheel is not None else compare(args.site_packages, source=source))
    except (CheckError, OSError, RuntimeError) as exc:
        print("ConfigWard engine check: " + (str(exc) if isinstance(exc, CheckError)
              else "Could not inspect the selected inputs."), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return {"exact": 0, "drift": 1, "incomplete": 2}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
