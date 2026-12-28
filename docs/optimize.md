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

The published 0.4.0 distribution includes the original Optimize command, but not the token-packing preview below.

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
a document, standalone HTML comment blocks (opening at the start of a
line with at most three leading spaces), and blocks containing recognized
structural syntax. Indented code does not start a standalone comment.
Comment bodies are excluded from duplicate candidates even when they
contain blank lines or fence-like text. An unclosed standalone comment is
excluded through the end of the document. These bytes still count toward
instruction size; this filter is not a full Markdown parser or semantic
duplicate detector.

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
siblings. It refuses discovered symbolic links, Windows reparse points and
hardlinked file leaves. Linked or reparse-point directories outside intentional
exclusions are not followed: the local relative location and a
`linked_directory` reason mark the inventory incomplete, even if other files
are readable. A directory with a supported instruction filename is reported
as `link_or_nonregular_file`; an ordinary directory may still contain nested
instructions eligible for review. MCP-specific filenames do not create this
instruction omission. At most 512 encountered directory omission paths are
retained independently of the file candidate budget. Additional encountered
omissions are summarized by a `directory_omission_limit` entry with a `count`
and no path; this is not a total for undiscovered parts of the project. Existing
directory access errors retain their separate aggregate count. The shared
bounded snapshot reader checks file identity at opening and before returning
the bytes; detected changes mark the review
incomplete. Run in trusted, stable directories: these checks are not a
filesystem sandbox and do not guarantee detection of all concurrent changes
or ancestor-link substitutions.

Limits are 1 MB per file, 512 candidates, 16 MB of successfully decoded file
bytes and 10,000 eligible paragraphs. Exceeded limits and read errors are
reported as incomplete reviews. Reports contain filenames and counts, not
instruction text; filenames may themselves be sensitive.

Exit codes: 0 means the supported review completed; 1 means warnings with
strict mode enabled; 2 means invalid input, no readable supported files, or
an incomplete review. A complete report is limited to the supported checks.
Use independent tokenizer measurements and representative agent sessions
before claiming actual context or cost savings.

## Measured token packing (development preview)

The optional `configward_token_pack` module packs an explicitly exported
literal or semantic Memory context into a measured token budget. It is
separate from the original instruction inventory and does not rewrite
AGENTS.md, other instructions, or stored memory. Install the optional
dependency from a reviewed development checkout:

~~~sh
python -m pip install ".[tokens]"
~~~

Select a reviewed local Hugging Face-compatible `tokenizer.json` matching
the model you intend to use. Supply its absolute file path. The tokenizer
is loaded directly from bounded local JSON, not from a repository ID;
ConfigWard does not select or download tokenizer files. Use a trusted
tokenizer and dependency installation. A local load is not an OS sandbox.
Padding, truncation and automatic special-token insertion are disabled
when measuring the exported text.

First export reviewed, nonsecret memory records, for example:

~~~sh
configward-memory --project /path/to/project context --kind decision --budget 12000 > context.json
~~~

Or use the semantic Memory context command documented in [Memory](memory.md).
Then prepare a report:

~~~sh
python -m configward_token_pack context.json --tokenizer /absolute/path/to/tokenizer.json --budget 1500
~~~

An optional repeatable `--keep RECORD_ID` pins a complete record from the
source export. All mandatory records are selected first; if any mandatory
ID is absent or the mandatory set does not fit, the command refuses the
request. Remaining records are considered in their original source order,
skipping records that do not fit. The final output preserves original
order and complete record bodies, titles and metadata, including semantic
scores when present. No text is automatically summarized, deduplicated
or rewritten. This is a deterministic greedy selection policy, not an
optimal knapsack solver or proof that omitted records are unimportant.

The report includes the token count of a baseline packed-format payload
containing all supplied records, the final payload token count, the
difference, token budget, mandatory and omitted record IDs, payload byte
length and SHA-256 digests of the tokenizer file and exact payload. It
distinguishes upstream omissions from records omitted by this operation.
The baseline is the normalized all-record payload, not the raw input file
or a complete agent prompt. To emit only the exact measured payload:

~~~sh
python -m configward_token_pack context.json --tokenizer /absolute/path/to/tokenizer.json --budget 1500 --payload-only > packed-context.json
~~~

Review the report and compare its payload digest with the emitted file.
Re-running after a changed input may produce a different payload. The
budget counts only compact ASCII JSON and its final LF, using the
explicit tokenizer, with no automatic special tokens. The outer report
is not included in the budget. The count excludes provider message
framing, tool schemas, model instructions and any additional encoding
or escaping by an agent client. It is not a prediction of provider
billing, nor a guarantee of matching proprietary tokenizers. Check the
Runtime's separate context byte limit before passing a reviewed payload;
Runtime previews can serialize context differently. Context selection
is not automatic agent injection.

Input memory context exports are limited to 65,536 bytes and 100 records;
tokenizer JSON is limited to 32 MiB. The token budget must be an integer
from 1 through 262,144. The payload is re-encoded for every candidate so
selection does not assume additive token counts. The command fails if
even the mandatory records and envelope cannot fit. Inputs are never
modified. Outputs can contain full note bodies; review sensitivity and
omissions before sharing. The existing credential-pattern heuristic is
not comprehensive secret detection. Exit status 0 means packing
completed; 2 means invalid input, tokenizer or budget.

Unit tests exercise selection and validation with a synthetic counter.
Installed-package CI also trains a tiny tokenizer locally and measures
the exact payload with the actual Tokenizers library, without downloading
any model. Actual provider usage and representative workload savings
still require independent measurement.
