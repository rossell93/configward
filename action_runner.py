"""Entry point for the ConfigWard composite GitHub Action."""

import os
import sys
from pathlib import Path

from configward import main


def run_action(workspace, path, strict):
    """Limit scans to an existing directory inside the caller's workspace."""
    if strict not in ("true", "false"):
        print("ConfigWard: strict must be true or false.", file=sys.stderr)
        return 2
    try:
        if not workspace or not path:
            raise ValueError
        root = Path(workspace).resolve(strict=True)
        requested = Path(path)
        if requested.anchor:
            raise ValueError
        target = (root / requested).resolve(strict=True)
        if not root.is_dir() or not target.is_dir() or not target.is_relative_to(root):
            raise ValueError
    except (OSError, RuntimeError, ValueError):
        print("ConfigWard: path must be an existing directory inside the workspace.", file=sys.stderr)
        return 2

    args = ["--json"]
    if strict == "true":
        args.append("--strict")
    args.extend(["--", str(target)])
    return main(args)


if __name__ == "__main__":
    raise SystemExit(
        run_action(
            os.environ.get("GITHUB_WORKSPACE", ""),
            os.environ.get("CONFIGWARD_SCAN_PATH", "."),
            os.environ.get("CONFIGWARD_STRICT", "false"),
        )
    )
