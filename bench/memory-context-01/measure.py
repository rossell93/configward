"""Measure local memory export against its original algorithm; no model calls."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import configward_memory as memory


BASELINE_REVISION = "2fe1597b7dda839cefcec57831f38ca7bafedaab"


def reference_context(project, *, query=None, kind=None, limit=20,
                      budget=memory.DEFAULT_CONTEXT_BYTES):
    """Original context selection from BASELINE_REVISION, with current I/O helpers."""
    limit = memory._limit(limit)
    if not isinstance(budget, int) or not memory.MIN_CONTEXT_BYTES <= budget <= memory.MAX_CONTEXT_BYTES:
        raise memory.StoreError("Context byte budget must be between 512 and 65536.")
    matches = memory._select(project, query=query, kind=kind)
    report = {"format": "configward-memory-context-v1", "notice": memory.NOTICE,
              "matched": len(matches), "included": 0, "omitted": len(matches), "records": []}
    for record in matches:
        if report["included"] >= limit:
            break
        report["records"].append(record)
        report["included"] += 1
        report["omitted"] -= 1
        if len(memory._encode(report)) + 1 > budget:
            report["records"].pop()
            report["included"] -= 1
            report["omitted"] += 1
    return report


def synthetic_records(count, body):
    return [{"id": f"{i:032x}", "kind": "note", "title": f"Synthetic note {i}",
             "body": body, "created_at": "2026-01-01T00:00:00+00:00",
             "updated_at": "2026-01-01T00:00:00+00:00"} for i in range(count)]


def wire(report):
    return (memory._encode(report) + "\n").encode("ascii")


def encoding_work(function, project, options):
    encode = memory._encode
    counts = {"calls": 0, "serialized_characters": 0}

    def measured(value):
        result = encode(value)
        counts["calls"] += 1
        counts["serialized_characters"] += len(result)
        return result

    with patch.object(memory, "_encode", side_effect=measured):
        function(project, **options)
    return counts


def measure(samples):
    cases = [
        ("20 ASCII notes", 20, "Useful synthetic detail. " * 8, 20, 12000),
        ("100 ASCII notes", 100, "Synthetic detail. " * 40, 20, 12000),
        ("512 ASCII notes, default budget", 512, "Synthetic detail. " * 40, 20, 12000),
        ("512 ASCII notes, maximum budget", 512, "Synthetic detail. " * 30, 100, 65536),
        ("512 Unicode notes, maximum budget", 512, "漢" * 1600, 100, 65536),
    ]
    result = {
        "format": "configward-memory-context-measurement-v1",
        "baseline_algorithm_revision": BASELINE_REVISION,
        "current_memory_source_sha256": hashlib.sha256(
            (ROOT / "configward_memory.py").read_text(encoding="utf-8").encode("utf-8")
        ).hexdigest(),
        "python": platform.python_version(), "platform": platform.system(),
        "samples_per_variant": samples, "warmup_rounds": 3,
        "scope": "Synthetic local memory.context calls, including SQLite reads and validation. "
                 "Excludes fixture setup, process startup, final CLI serialization and model calls. "
                 "Both algorithms use current shared I/O and validation helpers.",
        "cases": [],
    }
    with tempfile.TemporaryDirectory(prefix="configward-memory-measure-") as temporary:
        root = Path(temporary)
        home, project = root / "home", root / "project"
        home.mkdir()
        project.mkdir()
        with patch.object(Path, "home", return_value=home):
            for name, count, body, limit, budget in cases:
                records = synthetic_records(count, body)
                # Only this newly created synthetic store is written. Every timed
                # call still uses the normal bounded read and record validation.
                with memory._connect(project, write=True, create=True) as connection:
                    connection.execute("DELETE FROM records")
                    connection.executemany("INSERT INTO records VALUES (?,?,?,?,?,?)",
                                           [tuple(record.values()) for record in records])
                options = {"limit": limit, "budget": budget}
                expected = reference_context(project, **options)
                expected_wire = wire(expected)
                if wire(memory.context(project, **options)) != expected_wire:
                    raise AssertionError("Context output changed: " + name)
                functions = (("reference", reference_context), ("current", memory.context))
                for _ in range(result["warmup_rounds"]):
                    for _, function in functions:
                        function(project, **options)
                timings = {"reference": [], "current": []}
                for sample in range(samples):
                    for label, function in functions[::1 if sample % 2 == 0 else -1]:
                        started = time.perf_counter_ns()
                        report = function(project, **options)
                        elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000
                        timings[label].append(round(elapsed_ms, 6))
                        if wire(report) != expected_wire:
                            raise AssertionError("Context output changed during measurement: " + name)
                medians = {label: statistics.median(values) for label, values in timings.items()}
                result["cases"].append({
                    "name": name, "matched": count, "limit": limit, "budget_bytes": budget,
                    "included": expected["included"], "output_bytes": len(expected_wire),
                    "output_sha256": hashlib.sha256(expected_wire).hexdigest(),
                    "outputs_identical": True, "samples_ms": timings, "median_ms": medians,
                    "reference_over_current": medians["reference"] / medians["current"],
                    "encoding_work": {label: encoding_work(function, project, options)
                                      for label, function in functions},
                })
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=15)
    parser.add_argument("--output", type=Path, help="Save the JSON observation to this file")
    args = parser.parse_args(argv)
    if not 1 <= args.samples <= 101:
        parser.error("--samples must be between 1 and 101")
    output = json.dumps(measure(args.samples), ensure_ascii=True, indent=2) + "\n"
    if args.output is None:
        print(output, end="")
    else:
        args.output.write_text(output, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
