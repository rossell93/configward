# Workflow text validation measurement

This dependency-free Python 3.11+ harness measures the isolated change to
`configward_workflow._text` through two public operations: `workflow.status`
and the complete `orchestrator.preview`. It does not measure model calls,
agent task success, tokens, billing or a complete CLI process.

From the reviewed checkout, after tests finish and with no other benchmark
running, select a new result filename in an existing directory:

```sh
python -B bench/workflow-text-01/measure.py --samples 15 --output workflow-text-results.json
```

The output file is created only after all checks pass and is never overwritten.
The harness uses only the standard library. It creates temporary synthetic
context files and removes them after the run. `sys.executable` supplies the
regular executable required by preview validation; it is **never launched**.
Calls to `subprocess.Popen` and `socket.getaddrinfo` fail the run.

## Method

The baseline function is copied from commit
`0daf3f9dc8fb696acac49c972d2e9cffb195cd26`, with only its Python function name
changed. Its normalized-LF source hash is checked before measurement. The
other implementation is the actual `_text` loaded from the current checkout.
Both use all other current helpers, so this isolates text validation rather
than comparing two whole revisions.

| Scenario | Tasks | Criteria/task | Criterion UTF-8 budget | Evidence UTF-8 budget |
| --- | ---: | ---: | ---: | ---: |
| Small ASCII | 4 | 2 | 80 bytes | 80 bytes |
| Medium ASCII | 16 | 4 | 200 bytes | 400 bytes |
| Large ASCII | 32 | 8 | 400 bytes | 800 bytes |
| Large Unicode | 32 | 8 | 400 bytes | 800 bytes |

Text is cut only at valid UTF-8 boundaries; actual sizes are reported. Unicode
data includes accented letters, Japanese characters and an emoji. Each plan
has two ready tasks, the remaining tasks blocked by a dependency, and three
recorded evidence entries with allowed multiline controls. Preview routes the
two ready advisory tasks using two workers and two reviewed synthetic context
files. It only constructs the full proposal and its approval bindings.

Each operation and scenario has three warmup paired rounds followed by the
requested number of measured pairs. The first round runs baseline then
current; order reverses each round, including warmups. Garbage collection is
left in its normal state. `perf_counter_ns` times only the public function call,
including its normal validation, serialization within that function, context
reads and executable metadata checks. Timing excludes process startup, imports,
fixture creation, instrumentation, patch setup, comparisons and final result
serialization.

Untimed audit calls count Workflow validation and text-validation calls and
require the counts to match. For every audit, warmup and timed invocation,
checks outside the timing interval compare the **complete canonical output**,
including all approval digests, against the baseline output. They also verify
the expected task/job/status bounds and unchanged plan, policy, spec and context
bytes. A mismatch aborts without writing a result. Source hashes are checked
again at completion to reject a run whose source changed.

JSON results contain paired raw timings, medians/minima/maxima, the ratio of
baseline median to current median, median reduction percentage, validation
counts, complete-output hashes, approval digests, synthetic input dimensions
and normalized-LF source hashes. No raw previews, profile traces, prompts or
absolute source/executable/context paths are published. Preview hashes include
temporary paths and executable identity internally, so compare those hashes
between implementations **within one run**, not as cross-machine golden values.

## Results

One run on Windows 10.0.19044, AMD64, CPython 3.11.5 used three warmup pairs
and 15 measured pairs per operation/scenario. All raw samples and hashes are
preserved in [windows-python311.json](windows-python311.json). Medians in ms:

| Scenario | Status baseline | Status current | Preview baseline | Preview current |
| --- | ---: | ---: | ---: | ---: |
| Small ASCII | 0.2702 | 0.1732 | 4.1814 | 3.7655 |
| Medium ASCII | 2.1053 | 0.8325 | 11.9516 | 6.8845 |
| Large ASCII | 13.3289 | 4.1771 | 60.3689 | 23.2948 |
| Large Unicode | 13.2937 | 4.9018 | 62.6474 | 28.8606 |

The observed median reduction was 35.9–68.7% for status and 9.9–61.4% for the
complete preview. This is one local observation of these selected workloads.
All 304 invocations (including untimed audits and warmups) had equal complete
outputs and approval bindings and left inputs unchanged. Validation counts
remained one per status call and four per preview; text-validation counts also
matched. No process or DNS call was attempted, and source hashes stayed fixed.

## Limits

This is a local synthetic measurement, not an independent product benchmark.
The ASCII and Unicode cases exercise bounded valid plans; correctness on
invalid inputs belongs to the regression tests. Larger plans deliberately
exercise repeated validation and do not establish a typical workload mix.
Normal operating-system scheduling, filesystem cache and machine load affect
timings. Alternating order reduces one source of bias but does not remove it.
Fifteen samples do not establish general performance guarantees. Current
helpers, Python version and machine details are recorded so the scope of any
reported result can be assessed.
