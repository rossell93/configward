# Paired pilot 01 — MCP configuration maintenance

Eight fresh hosted coding-agent sessions completed two project-authored tasks. The standard-tools profile passed **4 of 4** submissions. The profile required to use ConfigWard also passed **4 of 4**. The assisted session finished later in all four pairs, with a median paired difference of **+7.603 seconds** (7,602.5 milliseconds before rounding).

| Task | Repeat | First profile | Standard tools (s) | With ConfigWard (s) | Paired difference (s) |
| --- | ---: | --- | ---: | ---: | ---: |
| Migrate Claude entries into an existing Codex file | 1 | Standard tools | 22.739 | 30.106 | +7.367 |
| Repair strict Claude JSON using two working client files | 1 | ConfigWard | 23.259 | 33.285 | +10.026 |
| Repair strict Claude JSON using two working client files | 2 | Standard tools | 23.821 | 30.182 | +6.361 |
| Migrate Claude entries into an existing Codex file | 2 | ConfigWard | 21.793 | 29.631 | +7.838 |

The elapsed time starts when the host has prepared the assignment, immediately before dispatch, and ends at submission. It includes agent startup, scheduling, model and shell interactions. Median total time was 22.999 seconds with standard tools and 30.144 seconds with ConfigWard. The paired difference above is calculated per row before taking its median. Provider token usage and billed cost were unavailable for all eight runs.

## What the agents did

The migration required copying three server definitions into an existing Codex TOML while retaining its fourth server and unrelated preferences. The grader checked argument order, an empty argument, Unicode, quotes and backslashes, and the exact remote URL. The repair required reconstructing strict JSON using working VS Code JSONC and Codex TOML references. The grader checked both reference files remained byte-identical and validated individual values, mappings and transport fields.

In both assisted repair sessions, the scanner reported a syntax error at line 2 and subsequently returned zero findings after the agent edited the file. Across the assisted sessions the wrapper recorded 13 invocations, including four help requests and nine checks on task inputs. Both assisted migration sessions selected the scanner; neither invoked the converter. In a separate check on the original migration input, strict scanning accepted the old, well-formed TOML. The migration grader rejected that same file because three server definitions differed from the desired source. This illustrates what the semantic acceptance check added.

## Scope and interpretation

The participants were live hosted ChatGPT coding agents. Both tasks used constructed handoffs based on ConfigWard's own portable configuration examples. Each profile had the same four opportunities, starting from identical files, with submission evaluated by the same previously frozen grader. Each assisted run had to invoke ConfigWard at least once. All eight scheduled submissions and all four matched pairs are present.

Correctness reached the maximum in both arms. These two tasks offer no evidence of additional acceptance successes from ConfigWard. The measured time includes the required tool interactions. The pilot does not isolate the scanner's runtime or establish which steps caused the elapsed-time difference. Generalization to more difficult tasks, other agents and production projects would require different workloads and further trials. This study used separate work directories on a shared host and project-authored grading. Provider deployment identifiers, per-run token use and billing data were unavailable.

## Inspect and replay

From a checkout, with Python 3.11 or newer, run:

```sh
python bench/pilot-01/verify.py
```

The verifier checks the evidence file hashes, reconstructs each submitted project in a temporary directory, runs the frozen graders, and recomputes the comparison using the repository scorer. It does not start new model sessions. All eight submissions and both task prompts can also be inspected directly.

- [Preregistration commit](https://github.com/rossell93/configward/commit/88b99f5ffcf6f729efcf538fa1e1fcbda410097a) and [timing and grading protocol](protocol.md).
- [Migration task](migration/task.md), [diagnosis task](diagnosis/task.md) and [study definition](study.json).
- [Submitted files, recorded ConfigWard commands and grading results](evidence/), [observations](observations.json) and [machine-readable comparison](comparison.json).

The study digest is `67984ba1234f0ad7280c05a68193dab632abe54f24f304227ca784ac9a4334af`. It binds the declared study inputs. Git history records the preregistration separately from the observed results.
