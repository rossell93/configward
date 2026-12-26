# Core usability pilot 01: prepare one reviewed migration

This is a local, project-authored synthetic pilot on the published GitHub
pre-release **0.5.0**, commit `668305bde20df25ba392555bcbe2c54d8a4145c4`.
It is not a human usability study, independent agent comparison or benchmark
of competitors. No model, MCP server or network request is invoked.

## Reproduce

Install the release wheel in a fresh dedicated Python 3.11+ environment,
using the release SHA-256 checksums. From a reviewed checkout, run:

```sh
python bench/core-ux-01/run.py --bin-dir /path/to/venv/bin
```

On Windows pass the environment's `Scripts` directory. The script writes
only temporary synthetic configurations and prints a JSON report. It checks
all outcomes rather than assuming them from exit codes. The 10 paired trials
alternate route order; report elapsed time measures local process launch,
execution and report handling, not user deliberation or install time.

Both routes aim only to **prepare a reviewed migration preview** for a
known stale local command while preserving one target-only server and one
unrelated target setting. The longer route runs scan, compare, then preview;
the direct route invokes preview alone. The comparison step explicitly
allows target-only servers, because migration preserves them. For a general
configuration audit or read-only comparison the tasks differ, so this pilot
does not show that scan or compare should be removed. Export is deliberately
out of scope: humans must review the approval-bound candidate before writing.

## Observed result

Fresh offline installation of the exact 0.5.0 wheel on Linux x86_64,
Python 3.12.16; see [raw observations](observed-linux.json).

| Route | CLI invocations | Paired observations | Median elapsed |
| --- | ---: | ---: | ---: |
| Scan → compare → migration preview | 3 | 10 | 244.466 ms |
| Direct migration preview | 1 | 10 | 97.972 ms |

- All **20/20 preview reports were identical** within the experiment.
- The baseline scan was clean with coverage 2/2; comparison identified one
  confirmed drift. Both previews proposed precisely one command replacement,
  reported 2 reference matches, zero candidate configuration findings, and
  verified complete intended TOML values while preserving the unrelated
  setting and target-only server.
- An unsupported selected reference option failed with exit 2 in both
  compare and migration preview. No input changed and no output was created.
- Neither route launched any agent, MCP server or remote endpoint; no user
  timing, token cost, security certification or general speedup is inferred.

**UX decision:** when the intended task is already a portable migration
preview, recommend the direct route rather than requiring three invocations.
For detecting drift without preparing a copy, use compare; for broader
syntax or risk review, use the corresponding independent diagnostics. The
separate approval/export/verify steps remain unchanged.

## Repair preview pilot

A separate source-checkout pilot at `6d0aa4057995b5c6a68acb9b6e9aa5b2993cece0`
compares Doctor JSON followed by Heal preview (two invocations) with
Heal preview alone (one invocation). It uses the same nine synthetic
configurations three times in alternating route order. Run locally:

```sh
python bench/core-ux-01/repair_preview.py
```

The 27 paired observations on Linux returned identical Heal JSON reports
and exit codes; all source hashes were unchanged and no destination was
created. Clean input needed no repair; ambiguous/unsupported input was
blocked. Two cases had Doctor coordinate plans but Heal refused because
of remaining configuration findings or static risk findings. A repairable
empty server mapping is not proof of integration coverage or security.
These are local synthetic process observations only; the script reports
local elapsed medians, not human or agent performance.

**UX decision:** for the explicit copy-preview goal, use Heal directly.
For diagnostic explanations or broader review, keep Doctor separate.
No export, authentication, server execution or approval exemption is
introduced; the human review and digest-bound new-copy steps still apply.
