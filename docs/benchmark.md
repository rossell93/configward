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

The installed package includes the versioned corpus. Existing v0.3.0
distributions do not yet include Benchmark.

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
