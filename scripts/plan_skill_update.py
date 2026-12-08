"""Read-only preflight for an explicitly reviewed ConfigWard skill update.

This tool does not replace existing skills or install anything. Review both
source bundles and the installed copy before planning an upgrade.
"""

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys


# Load the adjacent trusted installer even with `python -I -B`.
INSTALLER = runpy.run_path(str(Path(__file__).resolve().with_name("install_skill.py")))
FORMAT = "configward-skill-update-preview-v1"


class PreviewError(ValueError):
    """The selected skill update cannot be reviewed completely."""


def _fingerprint(bundle):
    entries = [[path, hashlib.sha256(bundle[path]).hexdigest()]
               for path in sorted(bundle)]
    encoded = json.dumps(entries, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def preview(project, client, *, previous_source, next_source):
    """Compare two complete trusted bundles against one selected installed copy.

    A blocked result means no update is approved. No changes are performed
    for either result.
    """
    if client not in INSTALLER["CLIENTS"]:
        raise PreviewError("Choose codex or claude.")
    old_bundle = INSTALLER["_bundle"](previous_source)
    next_bundle = INSTALLER["_bundle"](next_source)
    current = INSTALLER["check_installation"](project, client, source=previous_source)
    rows = []
    for path in INSTALLER["FILES"]:
        old, new = old_bundle[path], next_bundle[path]
        rows.append({
            "path": path,
            "status": "same" if old == new else "changed",
            "previous_sha256": hashlib.sha256(old).hexdigest(),
            "next_sha256": hashlib.sha256(new).hexdigest(),
        })
    eligible = current["status"] == "exact"
    status = ("blocked" if not eligible else
              "unchanged" if all(row["status"] == "same" for row in rows) else
              "ready-for-review")
    return {
        "format": FORMAT,
        "client": client,
        "target": current["target"],
        "status": status,
        "installed_status": current["status"],
        "legacy_present": current["legacy_present"],
        "extras": current["extras"],
        "previous_payload_sha256": _fingerprint(old_bundle),
        "next_payload_sha256": _fingerprint(next_bundle),
        "files": rows,
        "notice": (
            "Read-only planning only. A ready-for-review result is not approval "
            "to replace an installation, proof of native discovery, proof of "
            "authenticity or evidence of improved agent performance. Existing "
            "files must match the reviewed previous source byte-for-byte; "
            "modified, linked, missing or unexpected resources prevent an "
            "eligible update. Source bundles and directory ancestors must be "
            "trusted and stable. ChatGPT skills are not updated by this tool."
        ),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path,
                        help="Existing project with the selected client skill")
    parser.add_argument("--client", choices=tuple(INSTALLER["CLIENTS"]), required=True)
    parser.add_argument("--previous-source", required=True, type=Path,
                        help="Reviewed previous skills/configward source directory")
    parser.add_argument("--next-source", required=True, type=Path,
                        help="Reviewed candidate skills/configward source directory")
    args = parser.parse_args(argv)
    try:
        report = preview(args.project, args.client,
                         previous_source=args.previous_source,
                         next_source=args.next_source)
    except (PreviewError, ValueError, OSError, RuntimeError) as exc:
        # Never echo contents or raw third-party data on failure.
        if isinstance(exc, PreviewError):
            message = str(exc)
        else:
            message = "Could not safely compare the selected skill copies."
        print("Skill update preview: " + message, file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 1 if report["status"] == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
