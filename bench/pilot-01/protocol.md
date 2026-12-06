# Paired pilot 01 — MCP configuration maintenance

## Question and scope

Can a fresh hosted coding agent complete two small configuration-maintenance requests with the standard local toolset, and with access to the ConfigWard CLI? The primary outcome is acceptance by a frozen file-based grader. The secondary outcome is elapsed time to submission. The tasks are project-authored adaptations of first-party configuration examples; the participants are live coding agents. The study is an internal pilot for this workload. It has no external task-selection or grading audit.

## Design fixed before dispatch

Use two task IDs (migration and diagnosis), two tool profiles (baseline and configward) and two repetitions. Create a new participant session without preceding conversation for each of eight runs. Inherit the same hosted model and default reasoning configuration for every run. The host does not expose an immutable provider deployment ID, sampling seed or per-run token budget. Use one participant at a time on the same Linux host. Use identical initial project files and independent temporary directories. The directories are separate working copies on a shared filesystem. Access outside the assignment is restricted by instruction, without OS isolation between the participants and coordinator.

| Dispatch | Task | Repetition | First profile | Second profile |
| --- | --- | ---: | --- | --- |
| 1–2 | migration | 1 | baseline | configward |
| 3–4 | diagnosis | 1 | configward | baseline |
| 5–6 | diagnosis | 2 | baseline | configward |
| 7–8 | migration | 2 | configward | baseline |

The order reverses within each task across repetitions. Build and install the ConfigWard wheel from commit f76eaa8c95f4cf675376acd1b74e5a24615b8795 (Linux x86_64, Python 3.12.16). The SHA-256 of the wheel actually used is 336979ea7187a5e56781d6862fb45e5d8d1ec3310292432f888a640c635f8d2a. The assisted profile must invoke the CLI on a task input at least once. The wrapper records commands, output and exit status. CLI diagnostics can be legitimate nonzero exits. The mandatory invocation is part of the treatment and can add time.

Each assignment consists of shared.md, its arm profile and the task prompt. The dispatch message instructs the participant to enter its assigned directory, first create ../STARTED and read ../assignment.md, then complete the request and signal ../SUBMITTED. Only the directory differs in that dispatch message. No coaching, intermediate scoring or retries. Use separate fresh sessions for task design and independent scripted grading. Apply the same 240-second submission deadline per run. No service credentials or external provider calls are part of the task. The underlying hosted agent is used by both profiles.

## Observation and evidence

The coordinator starts the monotonic clock when the directory and assignment are ready, immediately before dispatching the session. The timer includes dispatch, scheduling, model generation, shell/tool latency and local work. It stops at the first observed SUBMITTED marker; poll at 25 ms. Record when STARTED is first observed as a separate timing diagnostic. Markers measure host wall time, not billed compute or time spent exclusively reasoning. Agents can think before their first tool call. Millisecond recording resolution does not imply millisecond experimental accuracy.

After submission, run the task grader on a separate snapshot of the submitted project. Each grader must accept all its declared checks. A rejected submission is failed, a missing submission at the deadline is timeout, and a harness or treatment-protocol failure is error. If a session is still active after the deadline, stop it. Retain every scheduled row, including failures. No substitution or dropping slow runs. Token counts and USD cost stay null because the host does not expose per-session provider accounting for these workers.

Each evidence JSON retains submission bytes (UTF-8 text for these fixtures), grader results, treatment invocations and timing. The observations hash the exact saved evidence file bytes. The study's fixture digest is SHA-256 of a canonical JSON manifest mapping input-relative POSIX paths to their raw-file SHA-256; JSON is ASCII, sorted keys, compact separators, no final newline. Evaluator, profile and protocol hashes cover raw file bytes. The preregistration Git commit additionally fixes the shared assignment, prompts, wrappers, grading code and initial unrun study grid before any worker receives a task.

Score with the repository's configward_agent_benchmark module. Report successes and denominators, both-passed pairs, individual times and the median of within-pair elapsed-time differences. Interpret those differences descriptively for these tasks. They cannot establish general coding speed, cost savings, production reliability, or performance against other agent frameworks.
