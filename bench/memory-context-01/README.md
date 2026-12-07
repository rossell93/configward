# Local memory context export measurement

This experiment measures the CPU work removed from `configward_memory.context`
when checking the exact byte budget for whole-record selection. It uses fresh
synthetic SQLite stores and no external models or competitive-study fixtures.

The original algorithm serialized the entire selected list for every candidate,
including candidates that did not fit. The optimized exporter encodes each
candidate once and accounts for accepted record bytes, commas, the changing
JSON envelope and the final LF. Reads and validation remain fresh on every call.
The selected records, their order and the ASCII JSON output remain identical.

## Reproduce

From a reviewed checkout, with Python 3.11 or newer and no optional dependencies:

```sh
python bench/memory-context-01/measure.py --samples 15 --output observation.json
python -m unittest -v tests.test_configward_memory
```

The harness compares the current public exporter with a copy of the selection
algorithm from commit `2fe1597b7dda839cefcec57831f38ca7bafedaab`. Both use the same
current SQLite, filtering, validation and serialization helpers, so this isolates
the selection change rather than comparing two complete historical installations.
It performs three warmup rounds and 15 paired measurements with alternating
execution order. Every timed call is followed by a byte-for-byte output check.
Temporary fixture creation and final CLI output serialization are outside timing;
normal SQLite reads and record validation are inside it. The script writes only
its temporary synthetic store and an explicitly requested observation file.

## Recorded observation

[Raw samples, output digests and serialized-work counts](windows-python311.json)
were recorded on Windows with Python 3.11.5 on 2026-12-06. The artifact includes
the SHA-256 of the measured memory module with normalized LF line endings.
Times below are medians, in milliseconds:

| Synthetic store | Byte budget | Original | Optimized | Original / optimized |
| --- | ---: | ---: | ---: | ---: |
| 20 ASCII notes | 12,000 | 2.19 | 1.94 | 1.13x |
| 100 ASCII notes | 12,000 | 15.32 | 12.10 | 1.27x |
| 512 ASCII notes | 12,000 | 73.49 | 55.23 | 1.33x |
| 512 ASCII notes | 65,536 | 144.83 | 44.45 | 3.26x |
| 512 Unicode notes | 65,536 | 197.60 | 159.98 | 1.24x |

For the fourth case, both exporters select 91 records and produce exactly 65,372
bytes. Characters serialized during selection fall from 30,839,816 to 482,185.
The optimized exporter makes more, smaller encoder calls; the saving comes from
not encoding accepted bodies repeatedly. Ordinary small-store use is included
to show the absolute scale of the improvement.

These are observations from one machine, with warm filesystem caches. Timing
varies by machine and load and is not a CI pass/fail threshold. Unicode-heavy
record validation remains substantial. This experiment establishes neither
fewer model tokens nor faster agent tasks, and makes no comparison with
Superpowers, ECC or another agent system.
