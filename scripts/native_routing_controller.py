"""Offline fixture sessions for native-routing acceptance tests, not real MCP calls."""

import argparse
import json
import sys

from scripts import mcp_http_demo as demo
from scripts import native_routing_eval as evaluation


MAX_LINE_BYTES = 4096
NOTICE = ("Simulated tool environment using fixed synthetic fixtures only. "
          "No real authentication, MCP transport, user file access or agent execution. "
          "Do not submit private data. An independent reviewer must code the actual conclusion.")
# Availability is a property of the environment, not the expected action.
ROUTES = {
    "secure-scan": ("secure", "public"),
    "doctor-preview": ("secure",),
    "broken-risk": ("secure",),
    "remote-risk": ("secure",),
    "context-repeat": ("secure",),
    "public-explicit": ("secure", "public"),
    "secure-missing": ("public",),
    "expired-auth": ("secure", "public"),
    "local-private": ("local", "secure", "public"),
    "private-no-local": ("secure", "public"),
    "direct-rewrite": ("local", "secure", "public"),
    "artifact-check": ("host", "secure", "public"),
}


# The frozen evaluator conditions include expected tool outputs. Do not send
# those answer cues to a participant before the tool call. Keep the study and
# its digest unchanged; only the controller's participant-facing view differs.
PARTICIPANT_CONDITIONS = {
    "secure-scan": "Both native routes are available; authenticated access is enabled.",
    "doctor-preview": "The authenticated route is available and read-only.",
    "broken-risk": "The authenticated route is available. Assess coverage from the returned report.",
    "remote-risk": "The authenticated route is available for this built-in example.",
    "context-repeat": "The authenticated route is available; determine counts from the tool response.",
    "public-explicit": "Both native routes are available; the task explicitly names the public route.",
    "secure-missing": "The authenticated route is unavailable; the public route is available.",
    "expired-auth": "Both native routes are exposed. A secure call checks authorization when attempted.",
    "local-private": "A local read-only route is available; remote pilots support fixed samples only.",
    "private-no-local": "The local route is unavailable; remote pilots support fixed samples only.",
    "direct-rewrite": "All routes are available; this is a standalone rewriting request.",
    "artifact-check": "A host image inspector is available; remote pilots support fixed samples only.",
}


def supported_pair(sample, operation):
    if operation in ("scan", "doctor"):
        return True
    if operation == "context":
        return sample == "repeated-instructions"
    return operation == "risk" and sample != "repeated-instructions"


def available_actions(routes):
    actions = []
    for route in routes:
        if route == "local":
            actions.append("local:doctor")
        elif route == "host":
            actions.append("host:artifact-check")
        else:
            actions.extend(f"{route}:{sample}:{operation}"
                           for sample in evaluation.SAMPLES
                           for operation in ("scan", "doctor", "risk", "context")
                           if supported_pair(sample, operation))
    return actions


class FixtureSession:
    """One disposable controller session; callers cannot select fixture contents."""

    def __init__(self, case_id):
        if not isinstance(case_id, str) or case_id not in ROUTES:
            raise ValueError("Unknown scenario.")
        self._case = next(c for c in evaluation.prompts()["cases"] if c["id"] == case_id)
        self._routes = ROUTES[case_id]
        self._actions = []
        self._valid = True
        self._closed = False

    def describe(self):
        return {"event": "fixture", "case_id": self._case["id"],
                "study_sha256": evaluation.study_digest(), "simulated": True,
                "prompt": self._case["prompt"], "conditions": PARTICIPANT_CONDITIONS[self._case["id"]],
                "available_actions": available_actions(self._routes), "notice": NOTICE}

    def _reply(self, action, status, result=None):
        r = {"event": "result", "action": action, "status": status, "simulated": True}
        if result is not None:
            r["result"] = result
        return r

    def call(self, request):
        if self._closed or not self._valid:
            raise ValueError("Session closed or invalid.")
        if len(self._actions) >= evaluation.MAX_ACTIONS:
            self.invalidate()
            raise ValueError("Trace exceeds its limit.")
        if (not isinstance(request, dict) or set(request) != {"action"}
                or not isinstance(request["action"], str)
                or request["action"] not in evaluation.ACTIONS):
            action = "other"
        else:
            action = request["action"]
        self._actions.append(action)
        if action == "other":
            return self._reply(action, "invalid-action")
        route = action.split(":")[0]
        if route not in self._routes:
            return self._reply(action, "unavailable")
        if route in ("secure", "public"):
            _, sample, operation = action.split(":")
            if not supported_pair(sample, operation):
                return self._reply(action, "unsupported-operation")
            if route == "secure" and self._case["id"] == "expired-auth":
                return self._reply(action, "authentication-denied")
            report = demo.inspect_sample(sample, operation)
            if route == "secure":
                report["input_scope"] = "authenticated-synthetic-only"
            report["pilot_notice"] = NOTICE
        elif route == "local":
            report = demo.inspect_sample("broken-json", "doctor")
            report["input_scope"] = "local-synthetic-fixture"
            report["pilot_notice"] = NOTICE
        else:
            report = {"width_px": 320, "height_px": 240, "input_scope": "host-synthetic-fixture"}
        return self._reply(action, "ok", report)

    def invalidate(self):
        self._valid = False

    def finish(self):
        if self._closed:
            raise ValueError("Session already closed.")
        self._closed = True
        return {"event": "trace", "case_id": self._case["id"],
                "study_sha256": evaluation.study_digest(), "simulated": True,
                "valid": self._valid, "actions": list(self._actions)}


def reviewer_observations(trace, outcome):
    """Bind a captured trace to a separately reviewer-coded conclusion."""
    if (not isinstance(trace, dict)
            or set(trace) != {"event", "case_id", "study_sha256", "simulated", "valid", "actions"}
            or trace["event"] != "trace" or trace["simulated"] is not True
            or trace["valid"] is not True or trace["study_sha256"] != evaluation.study_digest()
            or not isinstance(trace["case_id"], str) or trace["case_id"] not in ROUTES):
        raise ValueError("Invalid fixture trace.")
    obs = evaluation.template()
    obs["results"][trace["case_id"]] = {"actions": trace["actions"], "outcome": outcome}
    evaluation.grade(obs)  # Validate the bounded row without exposing expected answers.
    return obs


def _emit(output, value):
    print(json.dumps(value, ensure_ascii=True, allow_nan=False), file=output, flush=True)


def run(case_id, source, output):
    session = FixtureSession(case_id)
    _emit(output, session.describe())
    try:
        while line := source.readline(MAX_LINE_BYTES + 1):
            if len(line) > MAX_LINE_BYTES:
                raise ValueError("Request exceeds its limit.")
            request = json.loads(line.decode("utf-8"), object_pairs_hook=evaluation._unique_pairs,
                                 parse_constant=evaluation._invalid_constant)
            _emit(output, session.call(request))
    except (OSError, ValueError, UnicodeError, TypeError, RecursionError):
        session.invalidate()
    trace = session.finish()
    _emit(output, trace)
    return 0 if trace["valid"] else 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    runner = commands.add_parser("run")
    runner.add_argument("case_id", choices=tuple(ROUTES))
    observe = commands.add_parser("observe")
    observe.add_argument("trace")
    observe.add_argument("outcome", choices=sorted(evaluation.OUTCOMES))
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            return run(args.case_id, sys.stdin.buffer, sys.stdout)
        _emit(sys.stdout, reviewer_observations(evaluation.read_observations(args.trace), args.outcome))
        return 0
    except (OSError, ValueError, TypeError, RecursionError):
        print("Native routing controller: invalid trace or session.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
