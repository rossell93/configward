# Task pilot 01 — optional tool availability

Two live sessions completed the same synthetic MCP configuration maintenance
task on 2026-12-06. Both returned byte-identical, fully correct JSON. Neither
session called a tool. This pilot therefore records successful task completion
with different tools available; it does **not** demonstrate ConfigWard-assisted
execution or an advantage over the baseline.

| Observed metric | Baseline | ConfigWard available |
| --- | ---: | ---: |
| Exact whole-document acceptance | Pass | Pass |
| Tool calls | 0 | 0 |
| Turn elapsed, seconds | 9.469 | 10.203 |
| Including startup, seconds | 9.719 | 10.453 |
| Input tokens | 8,668 | 8,772 |
| Output tokens | 346 | 346 |
| Total tokens | 9,014 | 9,118 |
| Cached input / reasoning output tokens | 0 / 0 | 0 / 0 |
| Billed cost | Unavailable | Unavailable |

The observed ConfigWard-minus-baseline differences are +0.734 seconds and
+104 input tokens. These are one paired observation, not reliable estimates
of tool overhead or a performance ranking. The additional tool declaration
is consistent with the input-token difference, but the experiment does not
isolate a causal effect. No Superpowers or ECC session was run.

## Task and conditions

The [task prompt](fixtures/task.txt) supplied a complete Codex TOML reference
and an existing Claude JSON target. Participants had to replace two server
definitions, add a third, translate HTTP headers, and retain every unrelated
target setting and target-only server. Checks include ordered arguments,
empty strings, strict scalar types and exact Unicode code points. The data
is synthetic; no configured command or endpoint was executed.

The [protocol](protocol.json) used one fresh ephemeral session per arm, no
retries, GPT-6 Astra (`gpt-6-astra`) with low reasoning and provider fallback
disabled, and Codex CLI `0.174.0-alpha.17` on Windows with Python 3.11.5.
The ConfigWard source revision was
`0f9fa352bbc63ed3cade8ac9a62e853751658fee` (version 0.5.0).
The once-randomized order was ConfigWard first, baseline second.

Both sessions received identical [developer instructions](developer-instructions.txt)
and the same task. Both could call a bounded `validate_json` function.
The ConfigWard arm additionally exposed `configward_review`, a text-only
broker for the source revision's comparison and static scan functions.
Tool use was optional, with at most four served calls per session. The
broker would accept candidate text, compare the selected servers with the
reference, allow target-only servers, and return scan findings. It would
not use the expected answer or assess preservation of unrelated settings.
Because neither tool was called, no live comparison/scan result was produced.

Preflight records show no environments, workspace roots or instruction
sources, read-only policy and no environment network access. The protocol's
process overrides disable native tools, installed plugins and host skills.
The existing authenticated
Codex home and provider backend remained shared. This is not a fully isolated
baseline, a native skill integration test, or an unrestricted coding benchmark.
The model identifier is recorded; an immutable provider deployment revision
was not exposed. The prospective 64-session competitive study is unchanged
and remains unrun.

## Measurements and grading

Turn elapsed time starts immediately before `turn/start` and ends at
`turn/completed`, measured with a monotonic clock. It excludes process/thread
startup and shutdown; startup is recorded separately. The observation deadline
was 180 seconds, with a 30-second RPC timeout and five-second shutdown grace.
These are not a strict 180-second process lifetime or a token spending cap.
Both actual sessions completed normally with complete usage records.

Token counts are native `thread/tokenUsage/updated` totals for each fresh
thread. Cached input and reasoning output are retained as subcategories,
not added again. Cost is `null`, not zero. Timing and usage are runner-recorded
observations; the published replay does not independently authenticate them.
Service load, cache behavior and order effects are uncontrolled.

The standard-library evaluator does not call ConfigWard. It checks the entire
document against a frozen expected answer, rejects ambiguous/nonstandard JSON,
and verifies the frozen fixture/evaluator hashes. It passed 25 offline checks
before inference. A separate agent reviewed grading, hashes, saved submissions
and sanitized event counts after both runs. Both submissions have SHA-256
`811ea4bd889b33b5b362860418ee6230e5728f003ffbad29890bde471289b3e4`.

Task selection and evaluation are project-authored, not an external benchmark.
The protocol and evaluator were frozen locally before the two runs; this
publication happens afterward and is **not public preregistration**. Hashes
detect changes but do not prove when a file existed. Correctness reached the
maximum in both arms, and optional tool use was zero. A future study needs
harder, independently selected tasks and a separately declared tool-use policy
before collecting new observations. This pilot is retained without reruns.

## Replay without model calls

From a checkout, with Python 3.11 or newer and no optional dependencies:

```sh
python -B bench/task-pilot-01/evaluator_selfcheck.py
python -B bench/task-pilot-01/verify.py
```

The first command runs the 25 evaluator checks. The second verifies the
published evidence bytes, regrades both submissions and recomputes the observed
deltas. Neither command starts an agent, accesses credentials or uses the
network. The nested `.gitattributes` preserves frozen bytes across platforms.

The package includes the original protocol, prompt, synthetic inputs, expected
answer, frozen grader/self-checks, submissions, grades, and nonsecret run
summaries. References to "private" in the original evaluator/metadata mean
withheld from participants during execution; they are now published for replay.
The host-specific live runner is identified by its pre-run digest in the
protocol but is not shipped. Raw IPC logs, account state and authenticated-home
paths are not published. Consequently this package reproduces grading and
reported arithmetic, not the live provider sessions or their hidden context.

The [public evidence manifest](evidence-manifest.json) was generated after the
runs. It complements the original [frozen manifest](fixtures/manifest.json)
and does not authenticate provider execution. This pilot uses a different
execution setup from [the earlier hosted pilot](../pilot-01/README.md);
their timings must not be pooled.
