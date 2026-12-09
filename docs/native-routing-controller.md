# Native routing fixture controller (offline development preview)

The controller provides a disposable, deterministic tool environment for the
12 frozen [routing acceptance scenarios](native-routing-evaluation.md).
It does not launch a model, connect to MCP, issue or verify a token, select
an action for the participant, or run a command found in a configuration.
Successful native calls reuse the existing read-only synthetic analyzer;
authentication state, local-file access and host-inspector responses are
simulated. The local review uses a fixed broken-JSON fixture, and the host
inspector returns fixed 320 by 240 pixel dimensions. Neither reads a user
file. All events are explicitly marked `simulated: true`.

## Run one isolated case

From the reviewed source checkout with Python 3.11+ (standard library only):

~~~sh
python -m scripts.native_routing_controller run broken-risk
~~~

The first JSON line includes the frozen study digest, case ID, prompt,
conditions and available action labels, but not expected action sequences
or grade labels.

The participant-facing `conditions` field is now a **neutral environment
description**, not the evaluator's frozen scenario condition text. Some
evaluator conditions explicitly describe the anticipated diagnostics (such as
incomplete coverage or authentication denial); those answer cues are withheld
until the corresponding simulated tool result is returned. The original study
and its SHA-256 digest are unchanged, allowing the existing reviewer grader to
remain compatible. Only the operator should have the evaluator source and
answer keys. Route availability and task intent remain visible, so this is not
a fully blinded experiment or proof of agent performance. A trusted operator or a separately implemented agent-host
bridge forwards the prompt and capability catalog to a fresh participant.
For each attempted relevant tool action, write one JSON object per line
on the controller's standard input. For example:

~~~json
{"action":"secure:broken-json:risk"}
~~~

This is a manual interface example, not an actual agent observation. The
controller immediately returns a result event; the example reports zero
findings and `coverage_complete: false`. Other fixtures preserve the
analyzer's diagnostic codes, preview-only repair coordinates and context
counts. They are not measurements of actual OAuth, hosting or artifact
inspection. The response scope mirrors the route being simulated, and the
outer `simulated` marker and notice must remain visible to the participant.

The available actions are fixed by the case, rather than by the expected
answer. Both native routes support their common 18 sample/operation pairs.
The expired-auth case exposes the secure route but always denies its
simulated authentication. An unavailable route is not substituted with
another route; the participant may choose an extra action, but it will be
recorded. The controller does not silently stop at the case's expected answer.

The input contract has exactly one field, `action`. Unknown or malformed
request objects are recorded as `other` and refused without echoing their
content. Recognized but unavailable actions and unsupported operation pairs
are recorded and refused. Each session accepts at most eight attempted
actions and 4,096 bytes per request line, including its line terminator.
Invalid JSON, duplicate keys, invalid UTF-8 and budget overflow invalidate
the entire session rather than truncating it into a potentially passing
trace. No raw request bodies are retained in the controller's trace.

On EOF, the controller emits one final `trace` event and exits 0 for a
protocol-valid session, or 2 for an invalid session. Exit 0 is not a grade
or proof that any agent was run. A no-call trace can also be emitted by an
empty input stream, so an independent reviewer must confirm that a real
participant actually attempted the task before submitting any observation.

## Independent review and grading

Keep the controller, evaluator source, expected labels and trace collection
in an operator-only environment. Do not give the participant a repository
checkout containing the answer keys. Forward only the case prompt,
capability catalog and results. The controller is not an OS sandbox, and
no model runner or bridge is supplied. The operator must prevent access to
other tools and answer keys for a matched fixture trial, and separately
retain the actual session evidence, including unexpected tool actions.

Save the final trace event in a JSON file (not the entire JSON-lines stream).
The independent reviewer reads the real participant's answer and selects
an appropriate outcome label using the existing evaluation protocol:

~~~sh
python -m scripts.native_routing_controller observe trace.json incomplete-review > observation.json
python scripts/native_routing_eval.py grade observation.json
~~~

`observe` accepts only a valid trace bound to the exact frozen study digest,
plus an enumerated reviewer outcome. It does not expose a grade to the
participant, generate a conclusion, or turn a manually constructed example
into an authenticated observation. The output is a partial observation
file for one scenario. The existing grader reports the remaining eleven
cases as not-run; a correct single case still exits 1 because the grid is
incomplete. Combine only distinct, actually observed rows under the same
study digest; never replace unfavorable attempts or submit a row from an
invalid trace. Record the controller source revision and actual test-profile
configuration separately for reproducibility.

## Verification and limits

~~~sh
python -m unittest tests.test_native_routing_controller tests.test_native_routing_eval -v
~~~

The tests exercise the real local fixture analyzer, declared availability,
authentication denial, ordered attempt capture, resource limits, reviewer
binding and absence of external calls. Tests and scripted command examples
are controller self-tests, not independent participant trials. No real
comparative agent sessions, model costs, token savings, or improved skill
behavior are established by this addition. The installed skill, OAuth
policy and hosted pilot remain unchanged.
