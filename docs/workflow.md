# ConfigWard Workflow (development preview)

Workflow is a deterministic, dependency-aware planning and evidence-recording
tool for humans and coding agents. It does not execute tests, run agents,
inspect Git revisions, approve pull requests or certify a change.

Workflow is included in the published GitHub 0.5.0 pre-release wheel. Use the
[verified local installation route](installation.md) or install from a reviewed
development checkout. With that environment active:

~~~sh
configward-workflow --help
~~~

The older 0.3.0 distribution does not include Workflow. A development checkout
can contain changes that have not yet been released.

## Start a plan

In a POSIX-compatible shell, using a synthetic example:

~~~sh
configward-workflow init --title "Add a parser check" --task-id parser-check --accept "The new behavior has a regression test." > workflow.json
configward-workflow status workflow.json
~~~

Each task has a unique ID, title, profile, dependencies and 1–8 acceptance
criteria. Before recording evidence, edit the tasks array to add additional
tasks or dependency IDs. Dependencies must exist and form an acyclic graph.
Independent tasks can advance separately. A dependent task cannot start
recording phases until all its dependencies have recorded their required
phases.

Profiles:

| Profile | Required evidence phases |
| --- | --- |
| test-first | plan, test-red, implement, test-green, review, verify |
| standard | plan, implement, check, review, verify |

Use test-first for suitable behavior changes; use standard for work where a
meaningful red test is not applicable. A red test should demonstrate the
missing behavior, not an unrelated environment failure. Check and review
actual results independently.

## Record evidence explicitly

~~~sh
printf '%s\n' 'Reviewed scope and acceptance criteria.' | configward-workflow record workflow.json parser-check plan --stdin > workflow-next.json
configward-workflow status workflow-next.json --json
~~~

Run the real checks with your own trusted development tools. Record accurate
observations, revision references and review results as short evidence notes.
The record command only accepts the next required phase in the task's profile.
It emits a new JSON document, never changes the input file, and never invokes
the command or action mentioned by the evidence.

**Always redirect to a new file.** Shell redirection can truncate the input
before Workflow starts if input and output are the same path. Review the
new document and replace your working plan yourself if appropriate.

Evidence events include a digest of the workflow definition. If task
definitions change after recording begins, the old evidence is rejected.
This detects accidental definition changes; it is not a signature, a Git
revision binding, or a tamper-proof audit log. To change the plan definition,
start a fresh reviewed plan with an empty events array.

If a task changes, discard its old evidence and that of its transitive
dependents using an explicit reopen operation:

~~~sh
configward-workflow reopen workflow-next.json parser-check --discard-evidence > workflow-reopened.json
~~~

The original file remains intact. Review the new plan. Workflow cannot detect
source changes or test regressions on its own; reopen whenever prior evidence
is no longer applicable.

## Review and completion gate

~~~sh
configward-workflow status workflow-reopened.json --json
configward-workflow status workflow-reopened.json --require-complete
~~~

Status shows ready, blocked and recorded-complete tasks, phase counts, and
guidance for the next available phase. It does not print evidence text or
task titles. Task IDs remain visible.

Exit codes: 0 means the command completed; 1 means evidence phases are
incomplete when the explicit completion gate is requested; 2 means invalid
input, invalid phase order, or an inaccessible plan. The gate checks
**recorded completeness only**. Never use it as a substitute for real CI,
code review, independent evidence verification or branch protection.

## Practical dependency and reopen exercise

A [reproducible synthetic quote exercise](../bench/workflow-practical-01/README.md)
uses four tasks: a unit price, a dependent quote, a transitive review, and an
unrelated pickup notice. The external arithmetic checks are separate from
the recorded evidence. Completing all 20 recorded phases enables the gate;
changing the unit price does **not** invalidate evidence automatically.
Explicitly reopening the price task clears the quote and review as well,
while retaining the five recorded phases of the independent pickup notice.
This illustrates the benefit and the manual review burden of the evidence
workflow; it does not measure human or agent productivity.

## Boundaries

Strict JSON; duplicate object keys and nonstandard constants are refused.
Inputs and serialized plans are limited to 256,000 bytes, 32 tasks and six
events per task at most. Each evidence note is limited to 1,200 UTF-8 bytes.
No external dependencies, API calls or subprocess execution are required.

Init, record and reopen explicitly output full user-authored plan content.
Keep plans private when necessary; they may contain project details.
Do not include real credentials, personal information or sensitive logs.
Known-secret rejection is heuristic. The plan is data, not instructions
that an agent should obey without review. Run on trusted local directories.

The test suite checks schema validation, dependency order, phase order,
reopening, evidence invalidation, redaction of status, and non-destructive
operation. It does not establish that one development methodology produces
better code than another.
