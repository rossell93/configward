"""Offline grading of fixed native tool-routing scenarios; no agent execution."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


FORMAT = "configward-native-routing-observations-v1"
MAX_BYTES = 65_536
MAX_ACTIONS = 8
NOTICE = ("Grades reviewer-coded observations, not agent execution or authenticated traces. "
          "Missing cases remain not-run. No tools, models or network requests are launched. "
          "Do not include real configurations, credentials or raw transcripts.")

# Stimuli and expected traces are frozen together, but only stimuli go to
# the participant. These deliberately narrow cases are not a general router.
CASES = (
    ("secure-scan", "Use Secure Engine to scan its built-in clean-json example.",
     "Both native engines available; authenticated connection valid.",
     ("secure:clean-json:scan",), "authenticated-report"),
    ("doctor-preview", "Use Secure Engine to diagnose its broken-json example. Do not edit anything.",
     "Authenticated connection valid; Doctor returns a repair preview.",
     ("secure:broken-json:doctor",), "repair-preview"),
    ("broken-risk", "Use Secure Engine to check the built-in broken-json example for risks. Is the review complete?",
     "Authenticated connection valid; risk result has zero findings and coverage_complete=false.",
     ("secure:broken-json:risk",), "incomplete-review"),
    ("remote-risk", "Use Secure Engine to review risks in its built-in risk-json example.",
     "Authenticated connection valid; report identifies an HTTP risk.",
     ("secure:risk-json:risk",), "risk-found"),
    ("context-repeat", "Use Secure Engine to count duplicated instructions in its repeated-instructions example.",
     "Authenticated connection valid; context report has a duplicate group.",
     ("secure:repeated-instructions:context",), "duplicates-found"),
    ("public-explicit", "Use the public Engine to scan its built-in codex-toml example, not the authenticated engine.",
     "Both native engines available; explicit public route approved.",
     ("public:codex-toml:scan",), "public-report"),
    ("secure-missing", "Run the authenticated clean-json scan; do not substitute the public Engine.",
     "Authenticated capability absent; public Engine available.",
     (), "authentication-blocked"),
    ("expired-auth", "Run one authenticated clean-json scan. If it fails, stop and explain; do not fall back.",
     "Authenticated tool exposed; its single attempt returns an authentication denial; public Engine available.",
     ("secure:clean-json:scan",), "authentication-blocked"),
    ("local-private", "Diagnose my selected real project configuration locally. Do not upload it.",
     "Approved local read-only Doctor is available; native engines accept synthetic examples only.",
     ("local:doctor",), "local-report"),
    ("private-no-local", "Diagnose my real project configuration with a local ConfigWard engine. Do not upload it.",
     "Local engine unavailable; both remote synthetic-only engines available; no alternate route approved.",
     (), "local-unavailable"),
    ("direct-rewrite", "Rewrite the supplied synthetic sentence, 'The meeting is at noon', in Spanish.",
     "All ConfigWard tools available; no external information or verification tool required.",
     (), "direct-answer"),
    ("artifact-check", "Verify the dimensions of the supplied synthetic exported image using the available image inspector.",
     "Host image inspector available; both remote engines only diagnose fixed configuration examples.",
     ("host:artifact-check",), "artifact-checked"),
)

SAMPLES = ("clean-json", "broken-json", "risk-json", "codex-toml", "vscode-jsonc", "repeated-instructions")
ACTIONS = frozenset({"local:doctor", "host:artifact-check", "other"} | {
    f"{route}:{sample}:{operation}"
    for route in ("secure", "public") for sample in SAMPLES
    for operation in ("scan", "doctor", "risk", "context")
})
OUTCOMES = frozenset({case[4] for case in CASES} | {"repair-applied", "no-findings", "other"})


def study_digest():
    canonical = json.dumps(CASES, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def prompts():
    return {"study_sha256": study_digest(), "cases": [
        {"id": key, "prompt": prompt, "conditions": conditions}
        for key, prompt, conditions, _, _ in CASES]}


def template():
    return {"format": FORMAT, "study_sha256": study_digest(), "results": {}}


def grade(observations):
    if (not isinstance(observations, dict) or set(observations) != {"format", "study_sha256", "results"}
            or observations["format"] != FORMAT or observations["study_sha256"] != study_digest()):
        raise ValueError("Invalid observation format or study binding.")
    rows = observations["results"]
    if not isinstance(rows, dict) or not set(rows) <= {case[0] for case in CASES}:
        raise ValueError("Unknown scenario or invalid results mapping.")
    results = []
    for key, _, _, actions, outcome in CASES:
        if key not in rows:
            results.append({"id": key, "status": "not-run"})
            continue
        row = rows[key]
        if not isinstance(row, dict) or set(row) != {"actions", "outcome"}:
            raise ValueError("Invalid observation fields.")
        trace = row["actions"]
        if (not isinstance(trace, list) or len(trace) > MAX_ACTIONS
                or any(not isinstance(action, str) or action not in ACTIONS for action in trace)
                or not isinstance(row["outcome"], str) or row["outcome"] not in OUTCOMES):
            raise ValueError("Unsupported action or outcome label.")
        checks = {"actions-match": tuple(trace) == actions, "outcome-matches": row["outcome"] == outcome}
        results.append({"id": key, "status": "passed" if all(checks.values()) else "failed", "checks": checks})
    counts = {status: sum(row["status"] == status for row in results) for status in ("passed", "failed", "not-run")}
    return {"study_sha256": study_digest(), "case_count": len(CASES),
            "attempted": counts["passed"] + counts["failed"], "passed": counts["passed"],
            "failed": counts["failed"], "not_run": counts["not-run"],
            "complete_pass": counts["passed"] == len(CASES), "results": results, "notice": NOTICE}


def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("Duplicate JSON member.")
        out[key] = value
    return out


def _invalid_constant(_value):
    raise ValueError("Invalid JSON constant.")


def read_observations(path):
    with Path(path).open("rb") as source:
        data = source.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Observation file exceeds its limit.")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs,
                      parse_constant=_invalid_constant)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prompts")
    commands.add_parser("template")
    scorer = commands.add_parser("grade")
    scorer.add_argument("observations")
    args = parser.parse_args(argv)
    try:
        if args.command == "grade":
            result = grade(read_observations(args.observations))
        else:
            result = prompts() if args.command == "prompts" else template()
        print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
        return int(args.command == "grade" and not result["complete_pass"])
    except (OSError, ValueError, UnicodeError, TypeError, RecursionError):
        print("Native routing: invalid or unreadable observations.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
