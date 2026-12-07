"""Verify the installed advanced modules from outside the source checkout."""

import argparse
import importlib.metadata
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile


TESTS = (
    "test_configward_mcp.py",
    "test_configward_runtime.py",
    "test_configward_runtime_batch.py",
    "test_configward_runtime_parallel.py",
    "test_configward_semantic.py",
    "test_configward_token_pack.py",
    "test_configward_context.py",
    "test_configward_orchestrator.py",
    "test_configward_planning_performance.py",
    "test_configward_assist.py",
    "test_configward_agent_benchmark.py",
    "test_configward_quality_gate.py",
    "test_configward_heal.py",
    "test_configward_learning.py",
    "test_configward_router.py",
    "test_configward_compare.py",
    "test_configward_migrate.py",
)


def verify(version):
    root = Path(__file__).resolve().parents[1]
    dist = importlib.metadata.distribution("rossellforge-configward")
    if dist.version != version:
        raise RuntimeError("The installed distribution version differs from the release.")
    modules = [name.removeprefix("test_").removesuffix(".py") for name in TESTS
               if name != "test_configward_planning_performance.py"]
    # Optional SDK and tokenizer tests must not be silently skipped due
    # to missing dependencies. Semantic tests use synthetic encoders,
    # not a downloaded model.
    for name in ("yaml", "mcp", "tokenizers", "configward", *modules):
        spec = importlib.util.find_spec(name)
        if spec is None or spec.origin is None:
            raise RuntimeError(f"Required installed module missing: {name}")
        if Path(spec.origin).resolve().is_relative_to(root):
            raise RuntimeError(f"Module loaded from the source checkout: {name}")
    with tempfile.TemporaryDirectory(prefix="cw-advanced-installed-") as directory:
        for name in TESTS:
            subprocess.run([sys.executable, "-I", str(root / "tests" / name), "-v"],
                           cwd=directory, timeout=120, check=True)
    print(f"Installed ConfigWard {version}: {len(TESTS)} advanced test files passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="Expected installed version")
    verify(parser.parse_args().version)
