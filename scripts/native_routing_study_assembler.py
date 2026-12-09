"""Assemble operator-reviewed synthetic routing trials without assuming provenance.

No model calls, remote MCP, private transcripts or credentials are loaded.
All referenced JSONL streams are replay-checked against reviewed fixtures.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from scripts import native_routing_controller as controller
from scripts import native_routing_eval as evaluation
from scripts import native_routing_stream_audit as stream_audit


MANIFEST_FORMAT = "configward-native-routing-study-manifest-v1"
REPORT_FORMAT = "configward-native-routing-study-assembly-v1"
MAX_MANIFEST_BYTES = 65_536
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_STREAM_PATH = re.compile(r"[A-Za-z0-9._/-]{1,256}\Z")
NOTICE = (
    "Operator-assembled, replay-consistent synthetic observations only. "
    "Supplied transcript hashes and reviewer labels are not independently "
    "authenticated; this does not prove a real agent ran, or establish "
    "model quality, token savings or production authorization."
)


def _manifest(path):
    with path.open("rb") as source:
        payload = source.read(MAX_MANIFEST_BYTES + 1)
    if not payload or len(payload) > MAX_MANIFEST_BYTES:
        raise ValueError("Invalid manifest size.")
    data = json.loads(payload.decode("utf-8"),
                      object_pairs_hook=evaluation._unique_pairs,
                      parse_constant=evaluation._invalid_constant)
    if (not isinstance(data, dict)
            or set(data) != {"format", "study_sha256", "trials"}
            or data["format"] != MANIFEST_FORMAT
            or data["study_sha256"] != evaluation.study_digest()
            or not isinstance(data["trials"], list)
            or not 1 <= len(data["trials"]) <= len(evaluation.CASES)):
        raise ValueError("Invalid study manifest.")
    return data


def _stream_file(root, label):
    """Allow only explicitly enumerated, in-directory JSONL evidence paths."""
    if (not isinstance(label, str) or not _STREAM_PATH.fullmatch(label)
            or label.startswith("/")
            or any(part in ("", ".", "..") for part in label.split("/"))
            or not label.endswith(".jsonl")):
        raise ValueError("Invalid relative stream path.")
    path = (root / label).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Stream must be a regular file inside the manifest folder.")
    return path


def assemble(manifest_path):
    """Build a bounded partial observation grid from replayed operator files."""
    path = Path(manifest_path).resolve(strict=True)
    root = path.parent
    manifest = _manifest(path)
    seen_cases, seen_streams, seen_evidence = set(), set(), set()
    rows, evidence = {}, {}

    for trial in manifest["trials"]:
        if not isinstance(trial, dict) or set(trial) != {
            "case_id", "stream", "outcome", "participant_evidence_sha256"
        }:
            raise ValueError("Invalid trial fields.")
        case_id, outcome = trial["case_id"], trial["outcome"]
        digest = trial["participant_evidence_sha256"]
        if (not isinstance(case_id, str) or case_id not in controller.ROUTES
                or case_id in seen_cases or not isinstance(outcome, str)
                or outcome not in evaluation.OUTCOMES
                or not isinstance(digest, str)
                or not _SHA256.fullmatch(digest) or digest in seen_evidence):
            raise ValueError("Invalid or duplicate trial binding.")
        stream = _stream_file(root, trial["stream"])
        if stream in seen_streams:
            raise ValueError("Stream referenced by multiple trials.")
        report, trace = stream_audit.verify_stream(stream_audit.read_stream(stream))
        if trace["case_id"] != case_id or report["study_sha256"] != manifest["study_sha256"]:
            raise ValueError("Trial case or study does not match replayed stream.")
        partial = controller.reviewer_observations(trace, outcome)
        rows[case_id] = partial["results"][case_id]
        evidence[case_id] = {
            "case_id": case_id, "stream_sha256": report["stream_sha256"],
            "participant_evidence_sha256": digest,
            "attempted_action_count": report["attempted_action_count"],
            "replay_consistent": report["replay_consistent"],
        }
        seen_cases.add(case_id)
        seen_streams.add(stream)
        seen_evidence.add(digest)

    # Independent of the input manifest ordering: fixed frozen study order.
    grid = {
        "format": evaluation.FORMAT, "study_sha256": evaluation.study_digest(),
        "results": {case[0]: rows[case[0]] for case in evaluation.CASES if case[0] in rows}
    }
    graded = evaluation.grade(grid)
    summary = {
        "format": REPORT_FORMAT, "study_sha256": evaluation.study_digest(),
        "submitted": graded["attempted"], "passed": graded["passed"],
        "failed": graded["failed"], "not_run": graded["not_run"],
        "complete_contract_match": graded["complete_pass"],
        "cases": [evidence[case[0]] for case in evaluation.CASES if case[0] in evidence],
        "independent_agent_execution_verified": False,
        "notice": NOTICE,
    }
    return grid, summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="Operator-only, strict JSON study manifest.")
    parser.add_argument("--observations", help="Write verified partial grid; never overwrite.")
    parser.add_argument("--require-complete", action="store_true",
                        help="Return 1 and do not write if any of twelve cases is absent.")
    args = parser.parse_args(argv)
    try:
        grid, summary = assemble(args.manifest)
        if args.require_complete and summary["not_run"]:
            print(json.dumps(summary, indent=2, ensure_ascii=True, allow_nan=False))
            return 1
        if args.observations:
            with Path(args.observations).open("x", encoding="utf-8") as out:
                json.dump(grid, out, indent=2, ensure_ascii=True, allow_nan=False)
                out.write("\n")
        print(json.dumps(summary, indent=2, ensure_ascii=True, allow_nan=False))
        return 0
    except (OSError, ValueError, UnicodeError, TypeError, RecursionError, OverflowError):
        print("Native routing study: invalid, incomplete or unsafe input.",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
