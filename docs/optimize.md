# ConfigWard Optimize (development preview)

Optimize inventories the size of supported agent instructions and identifies
exact repeated plain-text paragraphs. It is an offline, read-only review;
it does not ask a language model to rewrite instructions or modify files.

Install from a reviewed development checkout:

~~~sh
python -m pip install .
configward-optimize .
configward-optimize AGENTS.md --json
configward-optimize . --file-budget 12000 --corpus-budget 48000 --strict
~~~

The published 0.3.0 distribution does not yet include Optimize.

## Metrics

The inventory includes UTF-8 file bytes (including a BOM if present),
decoded Unicode character counts (excluding a BOM), line counts, and
a token proxy equal to the ceiling of UTF-8 bytes divided by four.
The token proxy is a rough sizing heuristic, not a tokenizer, an API
usage metric, or a billing estimate. Different languages, code, and
model tokenizers can differ substantially.

The sum of files in a checkout is not the prompt that an agent actually
loads. Client-specific discovery, instruction precedence, conditional skill
activation, tool definitions and conversation context all affect real usage.
Default byte budgets (16,000 per file and 64,000 across the scanned corpus)
are configurable review thresholds, not model limits.

## Redundancy review

Only exactly matching eligible paragraphs of at least 80 characters and
12 whitespace-separated words are grouped. Newline separators within a
paragraph are normalized to LF; other text is not rewritten or normalized.
A limited Markdown filter excludes code fences, metadata at the start of
a document, and blocks containing recognized structural syntax. This is
not a full Markdown parser or semantic duplicate detector.

Each group reports file and line ranges, without displaying the paragraph
or its internal digest. Within-file redundant bytes count occurrences
beyond the first in each file. Cross-file repeated bytes count one occurrence
per additional file, so these two estimates do not double count. The counts
refer to normalized paragraph content, not entire file edits. No removal
is recommended automatically: repeated instructions can intentionally apply
to distinct scopes, and consolidating files can change precedence or loading.

## Scope, limits and exit codes

The tool scans AGENTS.md, CLAUDE.md, GEMINI.md and SKILL.md, with the
core dependency/build directory exclusions. Direct file mode does not scan
siblings. It does not follow discovered symbolic links or Windows reparse
points. Run in trusted directories; concurrently modified files and ancestor
links are outside its guarantees.

Limits are 1 MB per file, 512 candidates, 16 MB of successfully decoded file
bytes and 10,000 eligible paragraphs. Exceeded limits and read errors are
reported as incomplete reviews. Reports contain filenames and counts, not
instruction text; filenames may themselves be sensitive.

Exit codes: 0 means the supported review completed; 1 means warnings with
strict mode enabled; 2 means invalid input, no readable supported files, or
an incomplete review. A complete report is limited to the supported checks.
Use independent tokenizer measurements and representative agent sessions
before claiming actual context or cost savings.
