"""Verify the shipped source archive includes runnable regression fixtures."""
import argparse
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import tempfile


REQUIRED = {
    "pyproject.toml", "configward.py", "action_runner.py",
    "configward_benchmark_data/corpus.json", "tests/jsonc-cases.json",
    "tests/risk-cases.json", "examples/portable/.mcp.json",
    "examples/portable/.codex/config.toml", "test_configward_dispatch.py",
    "scripts/verify_installed.py", "scripts/install_skill.py", "scripts/install.py",
    "test_installer.py", "docs/installation.md",
    "skills/configward-development/SKILL.md",
    "skills/configward-development/references/commands.md",
    "skills/configward-development/LICENSE.txt",
}


def verify(archive):
    with tempfile.TemporaryDirectory(prefix="configward-sdist-") as directory:
        with tarfile.open(archive, "r:gz") as source:
            names = [PurePosixPath(name) for name in source.getnames()]
            roots = {name.parts[0] for name in names if name.parts}
            assert len(roots) == 1, "Expected a single distribution directory"
            relative = {PurePosixPath(*name.parts[1:]).as_posix() for name in names}
            assert REQUIRED <= relative, sorted(REQUIRED - relative)
            source.extractall(directory, filter="data")
        root = Path(directory) / roots.pop()
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-v"],
                       cwd=root, timeout=120, check=True)
    print("Source archive includes regression fixtures and passes its tests.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    verify(parser.parse_args().archive)
