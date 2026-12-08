# Competitive paired study 01 — design prepared, zero live trials

This kit is the next step after the first hosted MCP pilot. **No comparative
agent executions or winner are reported here.** Codex/Claude were unavailable
in the development environment used to prepare this study. All trials remain
unrun until an operator provisions and verifies the four real profiles.

- [Fixed protocol](protocol.md) and [pinned source revisions](profiles.json).
- Four fresh tasks: Python bug fix, Python feature, MCP migration, strict JSON repair.
- Four arms: base Codex, ConfigWard, Superpowers, ECC.
- Four repeats per task/arm = 64 fresh sessions with balanced order.

The pinned source trees are ConfigWard [7d23730](https://github.com/rossell93/configward/commit/7d237303805219ec513cb81950c77d18f7c116c4), Superpowers [22f0b46](https://github.com/obra/superpowers/commit/22f0b463e7a5e579904dd6211a520321035526f7), and ECC [4adeee6](https://github.com/affaan-m/ECC/commit/4adeee6732a12d1540f49a4d50a38ce8c97f9a53).
The pinned upstream READMEs describe [Superpowers' native Codex plugin](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/README.md)
and [ECC's native Codex plugin](https://github.com/affaan-m/ECC/blob/4adeee6732a12d1540f49a4d50a38ce8c97f9a53/README.md).
The pins are source revisions, not verified installations. Do not fetch
and execute third-party installers blindly, or install over your normal
agent settings. Review and provision isolated native profiles yourself.
A compatible exact version must be verified before an attempted trial.

## 1. Freeze actual conditions

Make a local conditions JSON with model (exact shared model identifier and
available deployment details), environment (actual client build/settings,
host, permissions and shared resources), and configurations (object with
baseline, configward, superpowers, ecc mapped to their actual nonsecret
profile-manifest SHA-256 digests). See conditions-template.json; its null
values intentionally cannot be frozen. Do not use the test-only conditions
from self_check.py for live trials.

~~~sh
python bench/competitive-01/study.py freeze conditions.json > study.json
python bench/competitive-01/study.py schedule study.json > schedule.json
~~~

Commit the actual study, protocol, pins, task and evaluator hashes and
schedule before dispatch. Retain the reviewed profile manifests and exact
installed artifact evidence. The kit does not install tools, request model
credentials or run agent sessions.

## 2. Stage and run each cell separately

~~~sh
python bench/competitive-01/study.py stage study.json inventory-fix baseline 1 trial-001
~~~

Stage in the emitted order, using a new destination each time. Pass only
the staged work directory and task.md prompt to the selected real Codex
profile. The evaluator and sample solutions must be inaccessible to the
agent; copy the staged files/prompt to an isolated execution environment,
not the repository containing the answers. See protocol.md for timing and
permissions. No agent session is launched by this helper.

## 3. Record and score actual outcomes

For each attempted trial, keep the full nonsecret session evidence
privately, hash its bytes, and place a JSON evidence record named
TASK-TOOL-TRIAL.json in a dedicated directory. Use evidence-example.json
as a field-shape guide; it has null placeholders and is not an observation.
Copy the actual submitted contents of the required files to the files
mapping. Mark completed, timeout or error; the grader derives pass/fail
for completed trials. Do not invent timing, token counts, costs or logs.
Unknown provider metrics stay null. Missing trial records remain not-run.
No retry or replacing unfavorable rows.

~~~sh
python bench/competitive-01/study.py score study.json evidence > results.json
~~~

For completed code tasks, the above refuses to run unless you explicitly add
`--execute-reviewed-code`. Only use that flag after reviewing code, in a
separate disposable, credential-free evaluation environment with enforced
resource and network restrictions. The script runs a child Python interpreter
on the selected submitted module; it is not an OS sandbox, and malicious
submissions can interfere with grading. Never run arbitrary untrusted
submissions on your workstation or privileged CI. Have an independent
reviewer validate code and evidence. No external tool or model is launched.
Data-only tasks do not execute submitted code.

The result includes the complete observation grid, per-completed-trial
grader checks and the existing paired comparison report. Actual session
and configuration hashes are caller attestations, not authenticated logs.
The kit checks fixed input bindings and regrades submissions; it cannot
verify the operator's installation, isolation, timing or provider billing.
No global ranking is produced.

For an optional per-task view, extract the `observations` object from
`results.json` into `observations.json` and score it against the same frozen
study (no grading, agent execution or model calls):

~~~sh
python -c 'import json; print(json.dumps(json.load(open("results.json", encoding="utf-8"))["observations"]))' > observations.json
python configward_agent_benchmark.py score study.json observations.json --by-task > by-task.json
~~~

The `by_task` array retains the declared task order, fixture/evaluator
hashes, full scheduled-trial coverage, and pairwise metrics for each task.
The default aggregate report is unchanged; unrun tasks remain visible and
missing measurements remain null. This view does not alter the frozen study
or establish superiority beyond the observed tasks.

## 4. Offline verification of the design

~~~sh
python bench/competitive-01/self_check.py -v
~~~

CI exercises the known good/bad synthetic examples, evidence validation,
balanced schedule, complete unrun grid and graders on three platforms.
These are protocol/regression tests, not actual agent trials.
