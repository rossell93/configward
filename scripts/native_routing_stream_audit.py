"""Replay-check bounded synthetic routing-controller JSONL output.

Checks internal event consistency, not who produced the stream.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from scripts import native_routing_controller as controller
from scripts import native_routing_eval as evaluation


MAX_STREAM_BYTES = 1_048_576
MAX_EVENTS = evaluation.MAX_ACTIONS + 2
FORMAT = "configward-native-routing-stream-audit-v1"
NOTICE = ("Synthetic fixture consistency check only. A matching stream can be "
          "manually fabricated; it does not prove a real agent ran, a user "
          "authorized a tool, or a remote connection was authenticated.")


def _same_json(actual, expected):
    """JSON wire types matter: 1 cannot substitute for true, or 0.0 for 0."""
    def canonical(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True, allow_nan=False)
    return canonical(actual) == canonical(expected)


def read_stream(path):
    """Read at most the fixed budget; never follow paths embedded in events."""
    with Path(path).open("rb") as source:
        return source.read(MAX_STREAM_BYTES + 1)


def verify_stream(data):
    """Replay the fixed fixture and compare every output before accepting its trace."""
    if (not isinstance(data, bytes) or not data or len(data) > MAX_STREAM_BYTES
            or not data.endswith(b"\n")):
        raise ValueError("Invalid synthetic stream envelope.")
    records = data.split(b"\n")
    if records[-1] != b"":
        raise ValueError("Unterminated synthetic stream.")
    records.pop()
    if not 2 <= len(records) <= MAX_EVENTS or any(not record for record in records):
        raise ValueError("Invalid synthetic stream record count.")

    try:
        events = [
            json.loads(record.decode("utf-8"), object_pairs_hook=evaluation._unique_pairs,
                       parse_constant=evaluation._invalid_constant)
            for record in records
        ]
        first = events[0]
        if not isinstance(first, dict) or type(first.get("case_id")) is not str:
            raise ValueError("Invalid fixture description.")
        session = controller.FixtureSession(first["case_id"])
        if not _same_json(first, session.describe()):
            raise ValueError("Fixture description differs from reviewed source.")
        for event in events[1:-1]:
            if not isinstance(event, dict) or type(event.get("action")) is not str:
                raise ValueError("Malformed synthetic result.")
            expected = session.call({"action": event["action"]})
            if not _same_json(event, expected):
                raise ValueError("Synthetic result omitted or altered.")
        expected_trace = session.finish()
        if expected_trace["valid"] is not True or not _same_json(events[-1], expected_trace):
            raise ValueError("Synthetic final trace differs from replay.")
    except (TypeError, KeyError, UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError("Invalid synthetic stream.") from None

    trace = expected_trace
    report = {
        "format": FORMAT,
        "case_id": trace["case_id"],
        "study_sha256": trace["study_sha256"],
        "stream_sha256": hashlib.sha256(data).hexdigest(),
        "attempted_action_count": len(trace["actions"]),
        "event_count": len(events),
        "replay_consistent": True,
        "independent_agent_execution_verified": False,
        "notice": NOTICE,
    }
    return report, trace


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("audit", help="Check all fixed JSONL output events.")
    audit.add_argument("stream")
    observe = commands.add_parser("observe", help="Check events, then attach reviewer outcome.")
    observe.add_argument("stream")
    observe.add_argument("outcome", choices=sorted(evaluation.OUTCOMES))
    args = parser.parse_args(argv)
    try:
        report, trace = verify_stream(read_stream(args.stream))
        result = (report if args.command == "audit"
                  else controller.reviewer_observations(trace, args.outcome))
        print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
        return 0
    except (OSError, ValueError, UnicodeError, TypeError, RecursionError):
        print("Native routing stream: invalid or inconsistent synthetic evidence.",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
