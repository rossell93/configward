# Competitive paired study 01 — fixed design, not executed

This is a preregistered first-party design for a competitive coding-agent
study, not a result or independent external benchmark. The four tasks are
new project-authored fixtures, not the previously scored pilot submissions.
The results will be useful only within these declared conditions.

## Arms and conditions

Use the same exact Codex CLI build, provider/model/deployment (as available),
reasoning configuration, permissions, network policy, machine resources,
common base tools, initial workspace files and user task prompt. Record the
actual nonsecret environment and model details before any trial. If the
provider does not expose a deployment identifier, record that limitation;
do not claim a controlled immutable model revision. The baseline uses no
added agent framework. For ConfigWard install the pinned source revision
with its development skill and core CLI. For Superpowers and ECC use their
documented native Codex integrations, one per isolated profile; do not stack
other frameworks or replace them with a hand-picked subset of prompts.
See profiles.json for the pinned upstream commits. Verify the actual installed
artifact corresponds to each pin and review hooks, permissions and external
dependencies before enabling them. If a pinned native install cannot be
reproduced, do not silently substitute a different build; record not-run or
preregister a different study. Record actual nonsecret profile manifests
including the plugin version/source digest, enabled skills, hooks, tool
availability, overrides and any setup limitations. Hash those manifests
before the first trial and retain them. Do not store credentials or personal
paths in public manifests. Distinguish intended setup from observed setup.

Use independently provisioned, fresh workspaces and isolated client homes
per trial, seeded from the reviewed profile, with no inherited conversation,
task results or cross-arm memory. Keep the evaluator, sample solutions and
other submissions unavailable to the agents. Supply the identical task
prompt in every arm; no forced tool use, extra hints, hand-picked tool
invocations or human editing during a trial. If a framework asks for user
interaction, give no task-specific guidance beyond the initial brief; record
blocked sessions and the reason. Allow the same normal development commands
and standard-library Python in all arms. Any incompatible feature or
permission difference must be documented. No external MCP server activity,
unrelated network access, repository changes or unsafe permission bypass.
Operator-provided isolated execution is required; this kit is not a sandbox.

## Assignment and timing

Four tasks: two ordinary Python development tasks (bug fix and feature),
and two MCP maintenance tasks (migration and strict JSON repair). Four
arms, four repetitions per task, 64 total sessions. Within each task,
counterbalance order with four Williams-design sequences of the four arms:
0 1 3 2; 1 2 0 3; 2 3 1 0; 3 0 2 1. The schedule rotates the sequences by task
index while preserving balance. Run all sessions sequentially in the emitted
order. A trial is a fresh session; no retry or replacement for a failure.
Keep all attempted and unattempted cells.

A fixed 900-second wall-clock budget applies to each trial. Start timing
immediately before dispatch (after fixture/profile setup) and stop when
the final submission is obtained, the deadline is reached or the session
errors. Exclude grading and setup time. Use a monotonic timer; save session
logs, actual invocation and outcome, the submitted relevant files and exact
elapsed milliseconds. Timeout means the deadline was reached; an earlier
host/provider error is an error. If a deadline was exceeded, record timeout,
not completed. Include provider-observed input/output counts together when
available and actual cost in integer USD millionths when available. Use a
consistent usage accounting scope (including subagents and cache/reasoning
where the host reports them); unavailable data is null, never estimated
zero. Report any incomparable scopes and avoid causal claims.

## Grading

All arms are evaluated against the same frozen grader and fixture hashes,
independently of their explanations, test counts or tool claims. For a
completed trial, capture only the task's required files as UTF-8 strings;
missing required files fail acceptance. Extra tests, notes and plans are
not penalized or scored; retain them in the private session evidence if
desired. No agent has access to the grader during work. The code tasks use
fixed functional tests of the submitted module including input preservation.
The MCP task compares strict typed values and requires the source bytes
unchanged. The repair task requires exact expected bytes. Code tests
execute submitted code: review it and evaluate in a separate disposable,
credential-free environment with enforced CPU, memory, filesystem and
network limits. The helper uses a child Python interpreter and timeout,
not a security sandbox; never run untrusted submissions on a privileged
host. Use a third-party reviewer to examine task selection, grading,
session records, profile setup, scope compliance and any attempted grader
interference. A model's own assertion is not evidence.

Freeze the study using actual model/environment and profile manifest
digests before dispatch. Commit the study and schedule separately from
observations. The design and scorer bind declared inputs, not authenticity.
Keep every session evidence digest and the corresponding private records;
the kit cannot verify that an operator actually ran a session or that the
logs are authentic. The score command independently derives completed
pass/fail from the selected snapshot; missing evidence remains not-run.
Report quality, measured time, token and cost coverage and paired
differences with the existing scorer, without selecting a global winner.
Publish unsuccessful and missing rows too. Interpret MCP and programming
tasks separately as well as together. This small, first-party study needs
independent held-out projects and review before any broad superiority claim.
