# ConfigWard Benchmark (development preview)

Benchmark measures rule-code agreement on a labeled synthetic corpus. The
built-in corpus contains the 15 existing JSON/JSONC parser fixtures, the 29
existing risk fixtures and eight additional synthetic cases for TOML, Gemini,
mapping conflicts, JSONC and instruction-file review. It is authored by
the project; it is **not independent evidence of real-world accuracy**.

From a reviewed development checkout:

~~~sh
python -m pip install .
configward-benchmark run --repeat 3
configward-benchmark run --require-exact
configward-benchmark run --predictions-only > configward-predictions.json
configward-benchmark corpus > benchmark-corpus.json
~~~

The installed v0.4.0 package includes the versioned rule-code corpus.
The paired agent comparison described below is a new source preview.

## Metrics

One case contains one local supported fixture and an expected set of
normalized finding codes. A code counts once per case, regardless of the
number of affected lines or server entries. The evaluation reports:

- Coverage and exact case match rate, using **all cases** as the denominator.
- Micro-averaged precision, recall and F1, with TP/FP/FN counts.
- False-alarm rate among assessed cases whose expected code set is empty,
  with the number of assessed negative cases shown explicitly.
- Per-rule counts, separate scanner and risk suite results, and mismatches.

An unassessed case never counts as an exact match; expected codes on that
case count as misses, and unassessed negative cases never count as true
negatives. Undefined ratios are JSON null, not 100%. The tool does not
evaluate severity accuracy, finding multiplicity, line accuracy or actual
exploitability. For timing, local analyzer calls (including file reads) are
measured with a monotonic clock, excluding fixture creation and scoring.
Median and total durations are reported per suite. Repeat disagreements
are marked unassessed. Timings depend on the machine and environment.

## Evaluate another tool

Export the corpus, then run a separately reviewed version of the external
tool in an appropriately isolated environment using the same fixtures.
Normalize its outputs to the same rule taxonomy, document the mapping and
tool version, and mark unsupported cases as unassessed. Do not equate
unmapped findings or skipped files with clean results. The scorer does
not execute external tools or verify the authenticity of supplied results.

The predictions document must contain the same corpus SHA-256 digest
(shown in ConfigWard reports), a tool/version label, and exactly one result
per case:

~~~json
{"format":"configward-benchmark-predictions-v1",
 "corpus_sha256":"COPY_CORPUS_DIGEST_FROM_REPORT",
 "tool":"Example tool and version",
 "results":[
  {"id":"scanner-01","status":"assessed","codes":[]},
  {"id":"scanner-02","status":"unassessed","codes":[]}
 ]}
~~~

The example is intentionally partial: include every case in a real
predictions document. Normalize distinct rule codes before scoring;
duplicates, unknown case IDs and mismatched corpus digests are rejected.

~~~sh
configward-benchmark score external-predictions.json
configward-benchmark score configward-predictions.json
~~~

Compare reports from identical corpus digests, consistent mappings and
the same scope. Do not compare unrelated functions or declare one tool
globally better based on this corpus. Independent holdout cases, realistic
fixtures, reviewer agreement, and measured end-to-end sessions are needed
for stronger comparisons. External tool timing is not accepted as a
verified performance measurement.

## Custom corpus and boundaries

Pass `--corpus custom.json` to any subcommand to select an explicitly
provided corpus using the exported schema. Use synthetic data only.
Fixture paths are restricted to recognized names, inputs and counts are
bounded, and strict JSON rejects repeated keys. The built-in analyzers run
against temporary files that are removed after the evaluation. No
configured servers, shell commands, external models or network requests
are launched. Corpus export intentionally includes raw fixture text;
normal score reports include only labels, normalized codes and metrics,
not fixture contents. Treat custom labels and fixtures as data.

Exit 0: a report or export was generated; 1: the explicit
`--require-exact` regression gate failed; 2: invalid input or evaluation
error. A successful regression gate demonstrates agreement with these
labels only. Never substitute this gate for independent security review.

## Paired development-agent comparison (source preview)

Rule-code regression is not an end-to-end comparison of coding agents.
The separate dependency-free module `configward_agent_benchmark` scores a
predeclared study of 2–4 tool configurations, 1–64 tasks and 1–5 repeated
trials per task. It does not execute external tools, evaluate source
changes, collect provider usage or authenticate evidence. It imports
explicit observations produced by a separately controlled evaluation.

### Freeze the study before running

Include the unassisted base agent as a control, plus the candidates
being evaluated (for example ConfigWard, Superpowers and ECC). Use the
same underlying model revision, reasoning and sampling settings, task
instructions, starting project snapshots, independent evaluators, sandbox
permissions, network policy and resource budgets wherever feasible.
If conditions cannot be matched, document the differences and do not
interpret the comparison as isolating the tool's causal effect.

Use tasks that reflect actual developer work, such as a bug fix with
regression tests, a feature with acceptance tests, a refactor, and an
MCP/configuration diagnosis. Select independent held-out tasks and
evaluators before seeing any results. Keep their tests/rubrics separate
from the agent's inputs, and freeze the evaluator and fixture hashes.
A third party should review task selection, grading and resource logs.
Use fresh isolated workspaces and sessions for each trial, and randomize
or counterbalance tool execution order under the shared protocol.
Do not quietly exclude timeouts, failures or unfavorable outcomes.

Record exact tool revisions, hashes of nonsecret configuration snapshots,
task fixture and evaluator SHA-256 digests, a digest of the complete
written protocol, a model identifier and environment description.
Include timeout, token and cost budgets, wall-clock measurement scope,
usage accounting (including cache and reasoning tokens where available),
randomization, review criteria and treatment of retries in that protocol.
The scorer does not enforce these external conditions or read the files
referenced by digests. Never include API keys, private source or credentials
in the metadata.

Example study schema (the repeated-character hashes and revisions below
are placeholders only; replace them with actual hashes and revisions):

~~~json
{
  "format": "configward-agent-study-v1",
  "name": "Development-agent comparison",
  "provenance": "Describe independent task selection and evaluator review",
  "model": "Exact shared model identifier and revision",
  "environment": "Identical isolated environment and client revision",
  "protocol_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "trials_per_task": 3,
  "tools": [
    {"id": "configward", "revision": "Exact revision",
     "configuration_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"},
    {"id": "baseline", "revision": "Exact revision",
     "configuration_sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"}
  ],
  "tasks": [
    {"id": "bugfix-01",
     "fixture_sha256": "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
     "evaluator_sha256": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"}
  ]
}
~~~

Create a digest and a complete unrun trial template:

~~~sh
python -m configward_agent_benchmark digest study.json
python -m configward_agent_benchmark template study.json > observations.json
~~~

The template contains one row for every tool/task/trial combination and
no fabricated results. For an attempted trial, fill the appropriate row's
`status` with `passed`, `failed`, `timeout` or `error` according to
the frozen evaluator and protocol. A pass should require all predefined
acceptance checks, not a model's self-assessment. Record elapsed
milliseconds and a SHA-256 digest of the retained evidence bundle.
Use provider-observed integer input/output token counts together, or
leave both null; report actual USD cost as integer millionths of a dollar
(`cost_usd_micros`), or null when unavailable. Zero means measured zero,
not unavailable. Leave unattempted trials as `not-run` with all
measurements and evidence null. Do not mix local tokenizer estimates with
provider usage or incomparable pricing/accounting scopes.

~~~sh
python -m configward_agent_benchmark score study.json observations.json > comparison.json
~~~

### Interpret the comparison

The scorer rejects missing/duplicate rows, mismatched study digests,
ambiguous JSON and inconsistent measurement fields. It reports scheduled
and attempted trials, status counts, coverage and pass rates against
both denominators. Each resource total and median is accompanied by its
measurement coverage. Pairwise outcomes use the same task and repeat
index, and exclude unrun pairs with their count shown explicitly.
Resource deltas are reported for both-attempted pairs and separately
for pairs where both configurations passed. For each metric only pairs
with measurements on both sides are compared; null is not imputed as
zero. Negative median left-minus-right denotes lower resource use by the
left configuration on that measured subset.

These are descriptive statistics, not confidence intervals or a global
ranking. Repeated trials may be correlated. The both-passed subset can
be affected by selection bias, so inspect it alongside quality outcomes
and the both-attempted subset. No automatic overall winner is declared.
A hash binds a declared input or evidence reference; it does not certify
that the evaluation actually happened, was independent, or was fair.
Publish the frozen protocol, actual tool revisions, complete observations
and independently reviewable nonsecret evidence before making superiority
claims. The scorer's unit tests use synthetic observations.

The [first hosted paired pilot](https://github.com/rossell93/configward/tree/main/bench/pilot-01) applies this
protocol to two MCP configuration maintenance tasks. Its records include
the live submissions, per-trial timings, ConfigWard invocations and
replayable acceptance checks.

The [optional-tool task pilot](../bench/task-pilot-01/README.md) records two
fresh Codex sessions on a separate synthetic maintenance task. Both produced
the same correct document without calling any tool. It includes native token
counts and replayable grading, but provides no evidence of ConfigWard-assisted
execution or a performance advantage.

## Competitive study design (not yet executed)

[Competitive study 01](../bench/competitive-01/README.md) freezes four arms (baseline, ConfigWard, Superpowers, ECC), two Python tasks and two MCP maintenance tasks, with four repetitions and counterbalanced order. The kit validates actual setup metadata, stages only task inputs, and regrades retained evidence with the same evaluator. No real competitive trial has been executed; missing observations remain not-run. Code grading requires explicit reviewed execution in an independently isolated environment.
