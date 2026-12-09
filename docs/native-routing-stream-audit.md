# Native routing: replay-consistency check for synthetic controller streams

The optional replay auditor detects incomplete, altered or inconsistent output
from the twelve-case offline fixture controller. It does **not** attest
participant identity, prove agent execution, validate OAuth, preserve private
transcripts, or turn simulated trials into independent experiments. Someone
with the repository code can still fabricate a consistent stream.

## Operator-only usage

Capture the complete standard output of a supervised controller session,
including its initial fixture event, all simulated tool-result events and final
trace event. Keep the stream in the operator-only environment and exclude
private inputs and model transcripts. Then run:

~~~sh
python -m scripts.native_routing_stream_audit audit controller-stream.jsonl
python -m scripts.native_routing_stream_audit observe controller-stream.jsonl incomplete-review > observation.json
python scripts/native_routing_eval.py grade observation.json
~~~

The first command reports the frozen study digest, stream SHA-256, event and
action counts, and whether the synthetic outputs exactly match a fresh
replay. The stream SHA-256 identifies those particular bytes; it is **not**
a signature, an identity proof or a chain of custody.

The second command validates the same stream before attaching the outcome
selected by an independent human reviewer. It emits one partial observation
for the existing grader. The human reviewer must inspect the participant's
actual conclusion and independently establish that a real participant ran.
Do not infer an observation from an empty synthetic controller session.
All remaining cases stay not-run until independently observed.

## Validation contract

The auditor uses the current repository controller and its fixed example
analyzer, without contacting providers or executing commands from fixtures.
It accepts only 2 through 10 newline-terminated JSON records within a
1,048,576-byte total budget, corresponding to one fixture, at most eight
results, and one final trace. Duplicate JSON members, invalid UTF-8,
nonstandard constants, truncated streams and extra events are refused.
The first fixture must exactly match the controller's current case metadata.
Every result is replayed in order, and the final trace must match every
recorded action. JSON wire types must agree, not just Python equality.

An invalid or incomplete stream exits 2 and is not quietly shortened into a
passing observation. A replay-consistent stream exits 0 even if a participant
made wrong choices: the separate frozen grader judges actions and outcome.
The auditor does not require the participant to call a tool for a no-call
case, and cannot distinguish an honestly observed no-call from an invented
one. Keep the exact source commit alongside external trial evidence.
Replaying an older transcript with a different controller source revision
may fail if participant-visible fixture descriptions changed.

This is a low-trust consistency helper, not an independent trial harness.
Before using findings to compare skills, provide a separately isolated agent
runner/host bridge, withheld answer keys, observed tool-call evidence,
recorded participant responses and an independent reviewer.
