# Development workflow

Apply the parts that resolve uncertainty in the current task. Keep the
user's requested result as the acceptance criterion; do not turn an ordinary
edit into an unrelated configuration audit.

## Choose a useful work unit

For a small, clear change, inspect the affected code, make the change and run
the relevant check. For work with several dependencies or uncertain behavior,
write a short plan of observable outcomes and check each as it becomes real.
Use existing project conventions before introducing another planning format.

Before a consequential design decision, compare realistic options against
the user's constraints. Ask about missing product decisions that would cause
rework. Choose routine implementation details autonomously when already
authorized, and state significant assumptions. Do not demand approval of a
plan the user has already approved.

For each meaningful work unit, identify:

- the requested behavior and the code or artifact that owns it;
- a concrete example that would distinguish success from the current state;
- the smallest verification that can observe that difference.

These can remain working notes; creating a file is not mandatory. Preserve
unrelated user changes and keep the diff focused on the intended result.

## Investigate a failure before changing its cause

Reproduce the reported behavior when tools and inputs permit it. Trace the
actual failing path: inputs, state transitions and boundary where expected
behavior diverges. Form a specific hypothesis and run a check that can
disprove it. Read the failure output before making another change.

If an attempt fails without new evidence, change the investigation rather
than repeating it. Missing credentials, unavailable dependencies or a denied
operation are capability limits, not permission to weaken controls. Continue
unaffected work and explain the remaining prerequisite.

## Implement with a meaningful regression check

For a bug or changed behavior, prefer a focused test that fails for the
intended reason before the fix. Then implement the smallest coherent change
and rerun that test plus affected checks. Use existing test conventions.
Test externally visible behavior or important invariants, not a restatement
of implementation details. Documentation or simple reversible edits may need
inspection or an existing check instead of a new test suite.

When a test cannot be run, retain the exact blocker and distinguish inspection
from execution. Do not replace a failed check with weaker assertions to make
the status green. New behavior may legitimately require updating expectations;
explain that change against the user's intended contract.

## Coordinate only when it helps

Delegate independent investigations or implementations when the host supports
agents and the work benefits from them. Give each worker a bounded outcome,
relevant paths, constraints, owned files and expected evidence. Avoid concurrent
edits to the same files. Share just the context needed for that task.

The coordinator must inspect the result and integrate compatible changes.
A worker saying "done" is a claim to verify. A second agent's review is not
proof of independence from shared instructions or a substitute for execution.
Keep simple work on one path when delegation adds more overhead than value.

## Review the delivered state

Inspect the final diff for scope, unintended behavior and missing cases.
Run checks suited to the change: focused tests first, then required integration,
packaging or platform checks. Repeat broader checks only when new edits,
failures or unresolved concerns warrant it. Verification must apply to the
revision being delivered, not a previous passing revision.

Use another review pass for substantial or risky changes when useful. Address
concrete findings, and rerun checks affected by the fixes. Keep plans, test
output and review judgments distinct: recorded evidence can be stale or wrong.

Finish by explaining what changed, why it satisfies the request, what actually
ran and what remains uncertain. Provide an artifact, diff or reproducible
result when possible. Claim completion only for the work that was performed.
