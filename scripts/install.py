"""Install ConfigWard core in a new, private virtual environment."""

import argparse
from email.parser import BytesHeaderParser
import hashlib
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile


DIST = "rossellforge-configward"
SOURCE = Path(__file__).resolve().parent.parent


class InstallError(ValueError):
    """An installation step could not complete."""


def _show(message, *, stream=None):
    """Report a result without turning a path-display problem into failure."""
    stream = sys.stdout if stream is None else stream
    encoding = getattr(stream, "encoding", None)
    if encoding:
        try:
            message.encode(encoding, errors="strict")
        except UnicodeEncodeError:
            message = message.encode(encoding, errors="backslashreplace").decode(encoding)
            print("Some characters are escaped for this console; use UTF-8 output for literal paths.",
                  file=stream)
    print(message, file=stream)


def _dist_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _check_wheel(path, expected_digest):
    fields = path.stem.split("-")
    if (path.suffix != ".whl" or len(fields) not in (5, 6) or not all(fields)
            or _dist_name(fields[0]) != DIST or not path.is_file()):
        raise InstallError("Choose a ConfigWard wheel with its original distribution filename.")
    with path.open("rb") as stream:
        if expected_digest is not None:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected_digest.lower():
                raise InstallError("Wheel SHA-256 differs from the supplied digest.")
            stream.seek(0)
        with zipfile.ZipFile(stream) as wheel:
            entries = [item for item in wheel.infolist()
                       if re.fullmatch(r"[^/]+\.dist-info/METADATA", item.filename)]
            expected_name = f"{fields[0]}-{fields[1]}.dist-info/METADATA"
            if (len(entries) != 1 or entries[0].filename.lower() != expected_name.lower()
                    or entries[0].file_size > 1024 * 1024):
                raise InstallError("Wheel has missing, ambiguous or unexpected distribution metadata.")
            metadata = BytesHeaderParser().parsebytes(wheel.read(entries[0]))
    if (_dist_name(metadata.get("Name", "")) != DIST
            or metadata.get_all("Name") != [metadata.get("Name")]
            or metadata.get_all("Version") != [fields[1]]):
        raise InstallError("Wheel distribution name or version differs from its filename.")
    return fields[1]


def _check_source():
    import tomllib

    with (SOURCE / "pyproject.toml").open("rb") as stream:
        name = tomllib.load(stream).get("project", {}).get("name", "")
    if _dist_name(name) != DIST:
        raise InstallError("Run the installer from a ConfigWard checkout or select --wheel.")


def _destination(path):
    # Resolve the parent only, so even a dangling link at the requested name is occupied.
    absolute = path.expanduser().absolute()
    parent = absolute.parent.resolve(strict=True)
    if not parent.is_dir():
        raise InstallError("The destination parent must be an existing directory.")
    result = parent / absolute.name
    if os.path.lexists(result):
        raise InstallError(f"Destination already exists: {result}. Select a new --dest.")
    return result


def _environment():
    # PIP_CONFIG_FILE=os.devnull also disables machine-wide pip configuration.
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("PIP_", "PYTHON"))
           and k.upper() not in {"VIRTUAL_ENV", "__PYVENV_LAUNCHER__"}}
    env["PIP_CONFIG_FILE"] = os.devnull
    return env


def _run(*args, cwd, env, capture=False):
    return subprocess.run(args, cwd=cwd, env=env, check=True,
                          stdout=subprocess.PIPE if capture else None, text=True)


def _verify(python, launcher, wheel_version, *, cwd, env):
    check = (
        "from importlib.metadata import distribution\n"
        "from pathlib import Path\n"
        "import configward, sys\n"
        "dist = distribution('rossellforge-configward')\n"
        "root = Path(sys.prefix).resolve()\n"
        "paths = (Path(configward.__file__), dist.locate_file(''))\n"
        "if not all(p.resolve().is_relative_to(root) for p in paths):\n"
        "    sys.exit('ConfigWard did not load from the new environment.')\n"
        "print(dist.version)\n"
    )
    version = _run(python, "-I", "-c", check, cwd=cwd, env=env, capture=True).stdout.strip()
    reported = _run(launcher, "--version", cwd=cwd, env=env, capture=True).stdout.strip()
    if reported != version or wheel_version is not None and version != wheel_version:
        raise InstallError("Installed distribution and CLI version checks failed.")
    listing = _run(launcher, "--tools", cwd=cwd, env=env, capture=True).stdout
    names = {line.split()[0] for line in listing.splitlines() if line.strip()}
    if not {"scan", "doctor"} <= names:
        raise InstallError("The installed launcher did not list the expected tools.")
    return version


def _reviewed_wheel(checker, path, sha256):
    report = checker["compare_wheel"](path, sha256=sha256, source=SOURCE)
    if report["status"] != "exact" or not report["record_verified"] or not report["entry_points_verified"]:
        raise InstallError("Wheel does not match the reviewed engine source and metadata.")
    return report["actual_sha256"]


def _reviewed_installation(checker, dest, fingerprint):
    # Use the trusted host's venv layout, without running the new launcher.
    site = Path(sysconfig.get_path("purelib", scheme="venv",
                                  vars={"base": str(dest), "platbase": str(dest)}))
    if not site.resolve().is_relative_to(dest):
        raise InstallError("Installed package directory is outside the new environment.")
    report = checker["compare"](site, source=SOURCE)
    if report["status"] != "exact" or report["actual_sha256"] != fingerprint:
        raise InstallError("Installed engine differs from the preflight payload.")


def install(dest, *, wheel=None, sha256=None, dry_run=False, verify_source=False):
    if sys.version_info < (3, 11):
        raise InstallError("ConfigWard requires Python 3.11 or newer.")
    if sha256 is not None and (wheel is None or not re.fullmatch("[a-fA-F0-9]{64}", sha256)):
        raise InstallError("Use --sha256 with --wheel and a 64-digit hexadecimal SHA-256 digest.")
    if verify_source and (wheel is None or sha256 is None):
        raise InstallError("--verify-source requires a local --wheel and reviewed --sha256.")
    # Load only the checker alongside this reviewed script, even under python -I.
    checker = runpy.run_path(str(SOURCE / "scripts/check_engine.py")) if verify_source else None
    dest = _destination(dest)
    bindir = dest / ("Scripts" if os.name == "nt" else "bin")
    python = bindir / ("python.exe" if os.name == "nt" else "python")
    launcher = bindir / ("configward.exe" if os.name == "nt" else "configward")
    if wheel is None:
        _check_source()
    else:
        wheel = wheel.expanduser().absolute()
        if not wheel.is_file():
            raise InstallError("Choose an existing local ConfigWard wheel.")
    if dry_run:
        if wheel is not None:
            if checker is not None:
                fingerprint = _reviewed_wheel(checker, wheel, sha256)
                _show(f"Reviewed engine payload: {fingerprint}")
            _check_wheel(wheel, sha256)
        _show(f"Would install from {wheel or SOURCE}\nEnvironment: {dest}\nLauncher: {launcher}")
        return

    env = _environment()
    with tempfile.TemporaryDirectory(prefix="configward-install-") as scratch:
        work = Path(scratch)
        artifact = SOURCE
        wheel_version = None
        fingerprint = None
        if wheel is not None:
            # Install the same private snapshot whose metadata and digest we checked.
            artifact = work / wheel.name
            if checker is not None:
                data = checker["_read_regular"](wheel, max_bytes=checker["MAX_WHEEL_BYTES"])
                if data is None:
                    raise InstallError("The selected wheel is missing.")
                artifact.write_bytes(data)
                fingerprint = _reviewed_wheel(checker, artifact, sha256)
            else:
                shutil.copyfile(wheel, artifact)
            wheel_version = _check_wheel(artifact, sha256)
        # Venv launchers embed absolute paths. Reserve and build at the final name.
        dest.mkdir(mode=0o700)
        owned = dest.lstat()
        try:
            _run(sys.executable, "-I", "-m", "venv", str(dest), cwd=work, env=env)
            options = ["--no-deps"]
            if wheel is not None:
                options.append("--no-index")
            _run(python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check",
                 "--no-input", "--no-cache-dir", "install", *options, str(artifact), cwd=work, env=env)
            if checker is not None:
                _reviewed_installation(checker, dest, fingerprint)
            version = _verify(python, launcher, wheel_version, cwd=work, env=env)
        except BaseException:
            if os.path.lexists(dest) and os.path.samestat(owned, dest.lstat()):
                shutil.rmtree(dest)
            raise
    if checker is not None:
        _show(f"Verified installed engine payload: {fingerprint}")
    _show(f"Installed ConfigWard {version} from {wheel or SOURCE}\nLauncher: {launcher}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=Path(".venv"),
                        help="New environment under an existing directory (default: .venv)")
    parser.add_argument("--wheel", type=Path, help="Install a trusted local ConfigWard wheel offline")
    parser.add_argument("--sha256", help="Expected digest of the selected wheel")
    parser.add_argument("--verify-source", action="store_true",
                        help="Require exact reviewed wheel and installed core payload (requires --wheel and --sha256)")
    parser.add_argument("--dry-run", action="store_true", help="Check inputs and display the planned installation")
    args = parser.parse_args(argv)
    try:
        install(args.dest, wheel=args.wheel, sha256=args.sha256, dry_run=args.dry_run,
                verify_source=args.verify_source)
    except (ValueError, OSError, RuntimeError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        _show(f"ConfigWard installation failed: {exc}", stream=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
