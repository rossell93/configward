"""Preview, build or verify a local, reproducible ConfigWard skills-only plugin ZIP."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import sys
import zipfile

if __package__:
    from . import install_skill
else:
    import install_skill


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
ICON = "docs/logo.svg"
SKILL_PREFIX = "skills/" + install_skill.NAME + "/"
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
# Seven 64,000-byte resources plus deterministic ZIP headers.
MAX_ARCHIVE_BYTES = 512_000
NON_SKILL_COMPONENTS = frozenset({
    "hooks", "mcpServers", "mcp_servers", "mcp", "apps", "commands",
    "lspServers", "lsp_servers",
})


class PackageError(ValueError):
    """Expected source, destination or local packaging-contract error."""


def _directory_path(path):
    """Inspect components before resolving them; never follow linked inputs."""
    for component in (*reversed(path.parents), path):
        install_skill._directory(component, required=True)


def _read_file(path):
    info = install_skill._info(path)
    if info is None or install_skill._linked(info) or not stat.S_ISREG(info.st_mode):
        raise PackageError("A required plugin resource is missing or not a regular file.")
    with path.open("rb") as stream:
        data = stream.read(install_skill.MAX_FILE_BYTES + 1)
    if not data or len(data) > install_skill.MAX_FILE_BYTES:
        raise PackageError("A plugin resource is empty or exceeds its size limit.")
    try:
        data.decode("utf-8")
    except UnicodeError:
        raise PackageError("Plugin resources must use UTF-8.") from None
    return data


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PackageError("Plugin manifest contains a duplicate JSON key.")
        result[key] = value
    return result


def _invalid_constant(value):
    raise PackageError("Plugin manifest must use standard JSON values.")


def _check_manifest(data):
    """Check this fixed bundle's contract, not the complete official schema."""
    try:
        manifest = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs,
                              parse_constant=_invalid_constant)
    except (ValueError, RecursionError) as error:
        if isinstance(error, PackageError):
            raise
        raise PackageError("Plugin manifest must be a valid JSON object.") from None
    if not isinstance(manifest, dict):
        raise PackageError("Plugin manifest must be a JSON object.")
    version = manifest.get("version")
    if (manifest.get("$schema") != SCHEMA or manifest.get("name") != install_skill.NAME
            or not isinstance(version, str)
            or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?", version)):
        raise PackageError("Plugin manifest has an unexpected schema, name or version.")
    if NON_SKILL_COMPONENTS.intersection(manifest) or "skills" in manifest:
        raise PackageError("This package supports implicit skills discovery only, without other components.")
    extensions = manifest.get("extensions")
    if not isinstance(extensions, dict) or set(extensions) != {"com.openai"}:
        raise PackageError("Expected the com.openai metadata extension only.")
    extension = extensions["com.openai"]
    if not isinstance(extension, dict) or NON_SKILL_COMPONENTS.intersection(extension):
        raise PackageError("The OpenAI extension must not declare executable components.")
    interface = extension.get("interface")
    if not isinstance(interface, dict) or interface.get("capabilities") != []:
        raise PackageError("The skills-only interface must declare an empty capabilities list.")
    if any(interface.get(key) != "./" + ICON for key in ("composerIcon", "logo")):
        raise PackageError("Plugin icons must reference the bundled ./docs/logo.svg.")


def _payload(root):
    _directory_path(root)
    _directory_path(root / "skills")
    _directory_path(root / "docs")
    resources = install_skill._bundle(root / "skills" / install_skill.NAME)
    payload = {SKILL_PREFIX + name: resources[name] for name in install_skill.FILES}
    payload["plugin.json"] = _read_file(root / "plugin.json")
    payload[ICON] = _read_file(root / ICON)
    _check_manifest(payload["plugin.json"])
    # Normalize only checkout CRLF; keep lone CR, Unicode separators and all
    # other content intact. The skill installer retains its exact-copy contract.
    return {name: data.replace(b"\r\n", b"\n") for name, data in sorted(payload.items())}


def _archive(payload):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED, allowZip64=False) as archive:
        for name, data in payload.items():
            entry = zipfile.ZipInfo(name, date_time=ZIP_TIMESTAMP)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            entry.compress_type = zipfile.ZIP_STORED
            archive.writestr(entry, data)
    return buffer.getvalue()


def _write_new(target, data):
    created = False
    try:
        with target.open("xb") as stream:
            created = True
            stream.write(data)
    except OSError:
        message = "Could not create the plugin ZIP; an existing destination is never overwritten."
        if created:
            # Trusted, nonconcurrently modified workspace only. Remove just
            # this call's new file, never a directory or a pre-existing file.
            try:
                target.unlink()
            except OSError:
                message += " The newly created partial file may remain; review it manually."
        raise PackageError(message) from None


def package(output, *, apply=False, root=ROOT):
    """Return a deterministic preview; --apply exclusively creates one ZIP."""
    try:
        selected = Path(output).absolute()
        _directory_path(selected.parent)
        target = selected.parent.resolve(strict=True) / selected.name
        if install_skill._info(target) is not None:
            raise PackageError("The output already exists. Select a new filename; no overwrite is supported.")
        payload = _payload(Path(root).absolute())
        archive = _archive(payload)
        report = {
            "status": "packaged" if apply else "preview",
            "output": str(target),
            "files": [{"path": name, "bytes": len(data),
                       "sha256": hashlib.sha256(data).hexdigest()} for name, data in payload.items()],
            "bytes": len(archive),
            "sha256": hashlib.sha256(archive).hexdigest(),
            "notice": "Local packaging-contract checks only; no official validation, installation, "
                      "network request or publication is performed. Text payloads normalize CRLF to LF.",
        }
        if apply:
            _write_new(target, archive)
        return report
    except install_skill.InstallError as error:
        raise PackageError(str(error)) from None
    except (OSError, RuntimeError):
        raise PackageError("Could not access the selected local package paths.") from None


def verify(archive_path, *, root=ROOT):
    """Compare a candidate's complete bytes with a freshly built reference.

    Never parse or extract the candidate as a ZIP; only trusted source
    resources are used to construct the expected bytes.
    """
    try:
        selected = Path(archive_path).absolute()
        _directory_path(selected.parent)
        info = install_skill._info(selected)
        if info is None or install_skill._linked(info) or not stat.S_ISREG(info.st_mode):
            raise PackageError("Expected an existing regular plugin archive; linked inputs are refused.")
        expected = _archive(_payload(Path(root).absolute()))
        if len(expected) > MAX_ARCHIVE_BYTES:
            raise PackageError("Reference archive exceeds the verification byte limit.")
        with selected.open("rb") as stream:
            actual = stream.read(MAX_ARCHIVE_BYTES + 1)
        if len(actual) > MAX_ARCHIVE_BYTES:
            raise PackageError("Plugin archive exceeds the verification byte limit.")
        return {
            "status": "exact" if actual == expected else "mismatch",
            "expected_bytes": len(expected),
            "actual_bytes": len(actual),
            "expected_sha256": hashlib.sha256(expected).hexdigest(),
            "actual_sha256": hashlib.sha256(actual).hexdigest(),
            "notice": "Read-only byte comparison against the selected checkout; no extraction, "
                      "installation, authentication or publication is performed.",
        }
    except install_skill.InstallError as error:
        raise PackageError(str(error)) from None
    except (OSError, RuntimeError):
        raise PackageError("Could not access the selected local package paths.") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="New ZIP in an existing trusted directory")
    mode.add_argument("--check", type=Path, help="Compare an existing ZIP without writing")
    parser.add_argument("--apply", action="store_true", help="Create the ZIP; default is preview only")
    args = parser.parse_args(argv)
    if args.check is not None and args.apply:
        parser.error("--apply requires --output and cannot be used with --check")
    try:
        if args.check is not None:
            report = verify(args.check, root=ROOT)
        else:
            report = package(args.output, apply=args.apply, root=ROOT)
    except PackageError as error:
        print("Plugin packager: " + str(error), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 1 if report["status"] == "mismatch" else 0


if __name__ == "__main__":
    raise SystemExit(main())
