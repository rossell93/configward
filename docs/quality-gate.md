# Quality Gate (source preview)

The quality gate is a dependency-free command for checking explicitly selected
JUnit test reports against a separately controlled policy. It is an additional
check, not a substitute for trusted test execution or independent review.

## Policy

Create a JSON policy outside the influence of the change being assessed:

~~~json
{
  "format": "configward-quality-policy-v1",
  "require_workflow_complete": false,
  "checks": [
    {"id": "unit", "min_passed": 50, "max_skipped": 0},
    {"id": "integration", "min_passed": 5, "max_skipped": 0}
  ]
}
~~~

Every required check needs a report, no failures or errors, at least the
specified number of passing testcases and no more than the permitted skipped
testcases. A policy has 1–16 distinct check IDs. Set
`require_workflow_complete` to true to additionally require a separately
selected ConfigWard workflow plan with all phases recorded in dependency order.
Recorded workflow evidence remains user-attested.

### Require specific regression tests (policy v2)

For critical acceptance or regression cases, opt into
`configward-quality-policy-v2`. Each check must then also include a
`required_passed_cases` list (empty if no named cases are required):

~~~json
{
  "format": "configward-quality-policy-v2",
  "require_workflow_complete": false,
  "checks": [
    {
      "id": "unit",
      "min_passed": 50,
      "max_skipped": 0,
      "required_passed_cases": [
        {"suite": "pytest", "classname": "tests.test_example", "name": "test_regression"}
      ]
    }
  ]
}
~~~

Each entry is the exact JUnit testcase identity: its enclosing suite's
`name`, testcase `classname` and testcase `name`. Use an empty string
for an absent suite name or classname; testcase name is mandatory.
Matching is literal and case-sensitive, with no globbing or normalization.
Use the actual identities from an independently trusted reference report.
Each check supports at most 128 distinct required identities, with up to
512 UTF-8 bytes per field. Control characters are refused.

The normal count and outcome thresholds still apply. A missing required
case adds `required-case-missing`; a required case that is skipped, failed
or errored adds `required-case-not-passed`, even when the skip allowance
or minimum passing count would otherwise be satisfied. Only reason codes
and normal counts are emitted, not the testcase identities. The v1 policy
and its strict field contract remain supported; the evidence manifest
format and revision/policy digest binding are unchanged. These checks do
not establish that a test body, assertion quality or producer is trustworthy.

## Produce and bind the evidence

First run the real tests in trusted CI or an otherwise controlled environment
against a known Git revision. Preserve the unmodified JUnit outputs. The
example below assumes that a trusted producer has set REVISION to the full
Git object ID that it tested, and created unit.xml and integration.xml.

~~~sh
python -m configward_quality_gate seal policy.json --revision "$REVISION" --report unit=unit.xml --report integration=integration.xml > evidence.json
~~~

If the policy requests workflow completion, also supply
`--workflow workflow.json` to both commands. The seal command records the
exact policy and artifact SHA-256 digests and supplied revision. It does not
test, sign, approve, or establish the provenance of these artifacts. Produce
the manifest in trusted CI after running the checks; do not generate a
replacement seal for unexpectedly modified or untrusted evidence.

## Evaluate the quality gate

Use the trusted evidence manifest, independently chosen expected revision and
policy, and the original reports:

~~~sh
python -m configward_quality_gate check policy.json evidence.json --revision "$REVISION" --report unit=unit.xml --report integration=integration.xml
~~~

The JSON result contains check statuses, counts, and reason codes. Exit
status 0 means the supplied checks satisfy the policy. Exit 1 means they
are blocked, and exit 2 means invalid input. CI must treat both nonzero
statuses as failure. A missing required report, digest mismatch, malformed
report, failure, error, too few passed tests, excessive skipped tests, or
an incomplete required workflow blocks the gate.

## Bind explicitly selected configuration inputs (policy v3)

A Git revision and test report can remain unchanged while a local or generated
configuration changes. The v1/v2 gate does not inspect those separate files.
For this case, opt into `configward-quality-policy-v3`, which retains v2's
required testcase checks and also requires a `required_inputs` array of 1–16
unique, non-sensitive IDs:

~~~json
{
  "format": "configward-quality-policy-v3",
  "require_workflow_complete": false,
  "required_inputs": ["mcp-config"],
  "checks": [{"id": "unit", "min_passed": 1, "max_skipped": 0,
              "required_passed_cases": []}]
}
~~~

Use a trusted producer to capture the exact selected inputs and reports, and
independently select the same logical inputs when checking. The policy declares
IDs only; it cannot instruct the gate to read a path. Select regular files of
at most 1,000,000 bytes explicitly, from stable trusted directories:

~~~sh
python -m configward_quality_gate seal policy.json --revision "$REVISION" --report unit=unit.xml --input mcp-config=synthetic-config.json > evidence.json
python -m configward_quality_gate check policy.json evidence.json --revision "$REVISION" --report unit=unit.xml --input mcp-config=synthetic-config.json
~~~

`diagnose` accepts the same input selections. V3 requires evidence manifest v2
and exactly one digest per required input. Missing, unreadable/unsafe or changed
input bytes block all test checks, even with an unchanged report and revision.
Unknown or duplicate selections and malformed manifests are invalid input.
V1/v2 continue to use evidence v1 and do not accept `--input`; acceptance-map
commands still require v2. Use a separate input-bound gate when needed.

This is a point-in-time byte comparison, not proof that tests ran using these
inputs, a multi-file atomic snapshot, provenance, or full configuration coverage.
It neither executes nor modifies inputs. The manifest contains IDs and hashes,
not paths or original bytes: keep it local and avoid sharing digests of sensitive
or low-entropy inputs, which may permit guesses or reveal equality. Use stable
trusted directories; do not reseal changed inputs to make stale tests pass.

## Compare test outcomes between revisions

The optional `compare` command detects changed outcomes without treating
an equal or higher total passing count as proof of unchanged test coverage.
Select comparable baseline and candidate JUnit reports from trusted CI,
with their independently recorded full Git revisions and SHA-256 digests:

~~~sh
python -m configward_quality_gate compare baseline.xml candidate.xml \
  --baseline-revision "$BASE_REVISION" --baseline-sha256 "$BASE_REPORT_SHA256" \
  --candidate-revision "$NEW_REVISION" --candidate-sha256 "$NEW_REPORT_SHA256"
~~~

The same strict bounded parser validates both reports. A baseline must
contain at least one passing testcase. The comparison uses the exact
suite, classname and testcase name tuple, not file order or total counts.
It reports how previously passing cases now pass, fail, error, skip or
are missing, and counts new and removed identities. It detects a regression
if a previously passing case no longer passes or if any candidate case
newly fails or errors (including a new case or one previously skipped).
An existing failure changing to an error remains an existing problem, not
a newly failing case. Renamed or moved identities count as removed and
added; review legitimate changes against the original baseline.

Exit 0 means no regression was detected within this limited definition;
exit 1 means a regression was detected; exit 2 means invalid input.
A no-regression result can still contain preexisting failures and newly
skipped tests, so require a separate `check` quality gate as appropriate.
No raw testcase identities or logs are emitted. No tests run, no baseline
is created or overwritten, and neither the revisions nor the supplied
digests establish provenance. Keep the environment, selection and test
runner comparable; retain original reports independently. Do not treat
comparison as verification that test bodies or assertions stayed unchanged.

## Map acceptance criteria to required test evidence

A passing quality gate does not show which task requirements are covered.
For testable criteria, prepare an explicit mapping from a reviewed
Workflow definition to a separately controlled v2 quality policy.
Use `require_workflow_complete: false` for this policy so acceptance can
be reviewed before completing the workflow; check recorded workflow
completion separately afterward.

~~~sh
python -m configward_quality_gate acceptance-template workflow.json policy.json --revision "$REVISION" > acceptance.json
~~~

The template contains an empty `cases` list for every criterion, identified
by task ID and its one-based position in the task's `acceptance` array.
An empty list does not satisfy a criterion. Review the original criteria
and fill each list with up to eight distinct testcases already required
by the corresponding policy check. For example, a mapping row may be:

~~~json
{"task":"task-1","criterion_index":1,"cases":[{"check":"unit","suite":"pytest","classname":"tests.test_example","name":"test_regression"}]}
~~~

Keep every criterion row exactly once. The mapping is bound to the
workflow definition digest, policy bytes and expected revision; regenerate
and review it after any of these changes. Maintain the mapping, policy
and evidence under independent trusted control. Do not assign arbitrary
passing tests to a requirement simply to satisfy the gate.

~~~sh
python -m configward_quality_gate acceptance-check workflow.json policy.json acceptance.json evidence.json --revision "$REVISION" --report unit=unit.xml
~~~

All the normal quality checks must pass. A criterion is reported as
`supported-by-reports` only if it maps to at least one required case
and every referenced check passes. This is intentionally conservative:
a different failed case in the same check also blocks the mapped
criterion. Unmapped criteria or any blocked quality check prevent a
successful overall result. Exit 0 means the supplied mapping and reports
support every criterion within this limited definition, 1 means blocked,
and 2 means invalid input. The output includes criterion positions,
check IDs, counts and digests, not criterion text or testcase names.

This does not infer a mapping, judge the semantic adequacy of a test,
authenticate the producer or prove that requirements were fulfilled.
Non-testable requirements and the quality of test assertions still need
independent review. The command does not run tests, modify the plan or
advance a workflow phase.

## Diagnose a blocked quality gate

Use the same trusted inputs as `check`, but select `diagnose` for
a fresh evaluation with ordered review guidance:

~~~sh
python -m configward_quality_gate diagnose policy.json evidence.json --revision "$REVISION" --report unit=unit.xml --report integration=integration.xml
~~~

Include `--workflow` when the selected policy requires it. The result
contains the unchanged quality-gate report and an `actions` list.
Each action includes the check ID (null for a global condition), reason
code, category and fixed guidance. Binding mismatches come first,
followed by missing, altered or invalid evidence, observed test
outcomes, coverage gaps and workflow completeness. Within the same
priority, policy/check order is preserved.

The command deliberately distinguishes invalid or unavailable evidence
from a reported failing testcase. It cannot determine an actual root
cause from a count or reason code. A passed gate has an empty actions
list. Exit codes remain 0 (passed), 1 (blocked), and 2 (invalid input).
It does not print failure logs, raw testcase names or selected paths,
execute tests, change source or automatically repair anything.
Preserve the original evidence and independently review any proposed
change before rerunning the checks. Never weaken the policy or regenerate
a seal solely to suppress a failure.

## Supported test reports and limits

The parser supports UTF-8 JUnit XML with a testsuite root or a testsuites
root containing flat testsuite children. It recounts individual testcase
outcomes instead of trusting suite counters, and requires any reported
counters to match. It accepts ordinary testcase elements with one or no
failure, error, or skipped outcome, plus standard data-only properties and
log elements. It deliberately refuses unsupported dialects, nested suites,
ambiguous test identities, unknown testcase attributes, DTD/entity
declarations, and conflicting counters or outcomes. A report containing
zero passing tests cannot meet a positive threshold.
Declaration-like text printed in a log (for example, an HTML doctype) is
accepted when encoded as XML text or CDATA. Actual XML DTD declarations are
rejected by the parser, including declarations with internal or external
entities. Logs are never executed or included in the gate's output, and
the evidence digest still binds the original unmodified report bytes.
Some pytest 9 reports include successful unittest subtests in aggregate
counts without emitting separate testcase elements. The gate refuses that
inconsistency rather than inflating the passing count. Use an unambiguous
JUnit producer or separately collected testcases; never edit totals to
conceal failed, skipped or unreported checks. Each report is limited
to 1,000,000 bytes and 10,000 testcases; metadata files are bounded.

## Trust boundaries

- A SHA-256 digest checks byte consistency, not authenticity. A revision
  label is supplied by the caller, not verified against a Git checkout.
- Keep the policy, expected revision, test commands, evidence production,
  and gate enforcement under independent trusted CI control. A party able
  to fabricate or replace all of these can fabricate a passing report.
- The gate measures reported test outcomes and thresholds, not test quality
  or code correctness. It does not prove that the declared tests were
  executed, enforce reviewer independence, or prevent untested changes.
- Use explicit paths to trusted local directories. The bounded reader
  checks leaf identity and rejects linked or nonregular artifacts. On Windows,
  compare object identities across pathname and opened-handle APIs and full
  metadata snapshots on the same handle, rather than relying on potentially
  stale pathname timestamps. It is
  not a filesystem sandbox or a guarantee against concurrent malicious
  modifications or linked ancestor directories.
- Reports do not expose raw test names, source text, log content, or workflow
  evidence. Check IDs and counts are included; do not place secrets in them.
- No subprocess, network request, model call, source write, Git operation,
  or merge is performed. The gate can be enforced by an external CI system.

The package CI includes the regression suite and a real pytest-generated
JUnit report evaluated by the installed v1 command. It also checks the same
report and revision with the installed v3 gate using an explicitly selected
synthetic configuration. Changing the synthetic input and omitting its
binding must each block the gate; restoring the original bytes must recover
the exact successful result without resealing. The report, policy and
manifest must stay unchanged. These are gate integration tests, not proof
that the tests ran with the synthetic configuration or independent evidence
that a different project passed.
