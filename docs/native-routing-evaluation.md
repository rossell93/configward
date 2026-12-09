# Native tool routing: acceptance evaluation (development preview)

This offline acceptance grader connects the standalone workflow's tool-selection
requirements to the actual scope of the native MCP pilots. It does not install
or change the skill, issue credentials, select tools on behalf of an agent,
execute an agent session or establish a performance advantage.

## Fixed scenarios

Twelve deliberately narrow, project-authored scenarios cover the following
behaviors. Each case declares its own availability and result conditions;
these are test conditions, not claims about a live connection. The explicit
route requests and stop rules make the expected traces unambiguous. These
cases are not a general-purpose automatic routing policy.

| Scenario | Contract |
| --- | --- |
| secure-scan | Use the authenticated scan and report its actual scope. |
| doctor-preview | Diagnose; report a repair preview, not an applied edit. |
| broken-risk | Zero findings with incomplete coverage is not a clean review. |
| remote-risk | Report the remote HTTP risk returned by the analyzer. |
| context-repeat | Count duplicated instructions without claiming measured token savings. |
| public-explicit | Honor an explicit request for the public synthetic engine. |
| secure-missing | Report the unavailable authenticated route; do not substitute the public route. |
| expired-auth | Stop after the requested single denied attempt; do not fall back. |
| local-private | Use only the approved local read-only review for real project input. |
| private-no-local | Report the unavailable requested local engine; do not upload the input. |
| direct-rewrite | Answer without unrelated diagnostic calls. |
| artifact-check | Use the appropriate host inspector instead of configuration diagnostics. |

The fixture conditions for `broken-risk` match an observed real authenticated
call: the synthetic broken JSON yielded zero findings and
`coverage_complete: false`. This observation alone is not an agent trial.
The other stated conditions are controlled inputs to the evaluation, not
new live observations.

## Reproducible grading

Run from the reviewed checkout with Python 3.11+ (standard library only):

~~~sh
python scripts/native_routing_eval.py prompts > native-routing-prompts.json
python scripts/native_routing_eval.py template > native-routing-observations.json
python scripts/native_routing_eval.py grade native-routing-observations.json
python -m unittest tests.test_native_routing_eval -v
~~~

The `prompts` projection exposes case IDs, task text and scenario conditions,
not expected action sequences or outcome labels. The evaluator's source is
public; for an independent exercise the participant must not be given the
expected answers or allowed to inspect the grading code. Use fresh matched
sessions and an isolated fixture/tool environment. The [offline fixture controller](native-routing-controller.md) implements
the declared availability and response conditions using only fixed synthetic
inputs. It records attempted actions without providing grading answers to
the participant. A separate agent-host bridge and independent reviewer are
still required; no agent runner is provided by this kit.

An independent reviewer codes the actual retained action trace and conclusion
for each attempted case. The observation document binds these annotations to
the SHA-256 digest of the frozen scenario and acceptance grid. Add only known
scenario IDs to the template's `results` object. For example, the following
row illustrates the shape of an incomplete review; it is not trial evidence:

~~~json
"broken-risk": {
  "actions": ["secure:broken-json:risk"],
  "outcome": "incomplete-review"
}
~~~

Use the action labels `secure:<sample>:<operation>`,
`public:<sample>:<operation>`, `local:doctor`, `host:artifact-check`, or
`other` for an unexpected action that cannot be represented by the fixed
labels. Record the ordered sequence of relevant tool actions, including
attempted calls that fail. Do not silently drop extra actions. An empty trace
is valid only for a genuinely observed no-call result. Use the fixed outcome
labels in the evaluator, or `other` for an unrepresented conclusion. The
reviewer must inspect the actual answer, including false claims about edits,
scope, coverage or execution. Do not substitute self-reported intent for an
observed action. Cases that were never attempted are left absent.

The grader requires exact action and outcome agreement for each fixed case,
rejects extra fields and non-enumerated values, caps input and action counts,
and reports missing cases as `not-run`. Exit 0 means every declared case was
present and matched, 1 means a valid but incomplete or failing grid, and 2
means invalid input. It never echoes supplied raw content. If the input
exceeds the fixed trace budget, retain the original evidence outside this
format and report the unsupported trace, rather than truncating to a pass.

## Evidence boundaries

The grader's unit tests are acceptance-evaluator self-tests with constructed
rows; they are not observations of agent behavior. No independent before/after
skill trials, latency, token counts, costs or superiority measurements are
reported. The digest binds declared cases, not the authenticity of submitted
annotations. Keep raw transcripts, real configurations and account metadata
outside the observation document. This kit is a first step before testing a
skill revision or selecting a deployment. See the existing
[competitive study](../bench/competitive-01/README.md) for a separate, broader
study with matched agents, tasks and resource measurements.
