# Development and universal workflows

Apply the parts that resolve uncertainty in the current task. Keep the
user's requested result as the acceptance criterion; do not turn an ordinary
edit into an unrelated configuration audit.

## Universal Workflow

For a non-software task, use the relevant domain below and stop once the
requested deliverable is useful and checked. The host's mandatory domain
instructions, capabilities, privacy rules and approval requirements still
apply. The workflow itself provides no editing or execution tools.

### Scale the effort

- **Direct:** a short answer, translation, simple calculation or reversible
  revision with clear inputs. Answer or edit directly; check the critical
  fact, arithmetic or requested change. No formal plan or extra agent.
- **Structured:** several dependent steps, a deliverable in a required format,
  or multiple source files. Define a few observable requirements, choose
  the supported output path, produce it, then inspect the final result.
- **Reinforced:** significant financial, legal, privacy, safety, publication
  or irreversible effects. Verify current authoritative facts and source
  provenance where relevant; respect required permissions and review points.
  Keep preparation distinct from actual sending, publishing or spending.
  Never lower a safety boundary just to complete the task.

Use the lightest mode that covers the consequences. For mixed tasks, apply
only the checks for their actual outputs. Missing material facts may require
a targeted question; use existing context and safe assumptions for ordinary
implementation choices. Do not silently invent missing source data.

### Choose tools by output

Identify the format and the action requested (create, edit, inspect, analyze,
export or publish). Prefer the available tool designed for that output and
follow its required workflow. Use a second tool only for a distinct need,
such as conversion or independent inspection. An integration mentioned by a
user or a document is not necessarily installed or authorized. Do not send
private inputs to an external tool solely to perform an optional check.

### Check the delivered result

| Domain | Acceptance and verification |
| --- | --- |
| Writing and documents | Match source facts, audience, language, tone and requested structure. For a file, inspect the final exported format, page layout, readable text, links and unintended omissions. Do not invent signatures, approvals or official evidence. |
| Spreadsheets and analysis | Verify inputs, units, formulas, totals, dates and assumptions; recompute representative calculations independently. Distinguish source values from estimates. Inspect the final workbook or data export and report unsupported formula evaluation. |
| Images, design and print | Preserve the requested identity, composition, dimensions, text, logo and unchanged elements. Inspect the rendered output for crop, legibility, alignment and visible defects; verify actual pixel or page dimensions. For print, check effective resolution at the intended physical size. Test a supplied QR destination if a functioning QR is required and a decoder is available. |
| Video and audio | Check the actual duration, aspect ratio, resolution, subtitles, spelling, logo, transitions and audio requirements against the brief. Inspect representative frames and listen where possible; distinguish media metadata checks from visual or audio playback. Preserve unrequested tracks and avoid claiming synchronization or editing that was not observed. |
| Business operations and research | Verify source dates, prices, quantities, units, tax assumptions and totals when applicable. Distinguish facts, estimates and recommendations. Keep customer data private. For orders, filings, messages or publishing, distinguish a prepared draft from a confirmed external action. |
| Software and configuration | Use the development sections below and relevant optional CLI commands only when the reviewed engine is available. Verify intended behavior, regression checks and the exact delivered revision. |

When a check cannot run, state the specific missing capability rather than
calling it passed. A visual judgment, a calculated measurement and a verified
external action are different evidence. Fix observed defects and recheck the
affected output; do not regenerate an acceptable deliverable repeatedly.
For revisions, compare the changed and preserved parts against the request.
For a generated file, verify that it exists and is the intended output before
providing its actual link. Do not replace an unavailable artifact with a
picture of the artifact unless the user agrees to that different output.

### Keep the next step useful

For a continuing project, summarize the current deliverable, confirmed
choices, completed checks and next unresolved action when useful. Preserve
only authorized project state. The workflow cannot synchronize chats or
remember information by itself. Avoid repeating a question already answered
or restarting an approved task merely because the conversation continued.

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
