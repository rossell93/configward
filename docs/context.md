# Context Intelligence (source preview)

Prepare a task-bound context from explicit project memory, with an optional
local semantic retrieval model and an actual local tokenizer. The preparer
does not scan project source files, generate or rewrite memories, call a
model provider, or launch an agent.

## Prepare and review

Use a validated Workflow plan and a ready advisory task that has a current
default Runtime assignment (plan, review or verify). Select an existing
project memory store, a nonsecret retrieval query and an absolute path to
a reviewed local Hugging Face-compatible tokenizer JSON.

~~~sh
python -m pip install ".[tokens]"
python -m configward_context prepare workflow.json task-1 --project /path/to/project --query "token budget" --tokenizer /absolute/path/to/tokenizer.json --prompt-budget 2500 > context-report.json
~~~

Use a new report file; output redirection can overwrite files. The query
is used only for local retrieval, not added to the Runtime prompt. The
report contains full selected memory records and must be kept private
and reviewed before use.

Options:

- `--context-budget`: maximum exact serialized context bytes, including
  the final LF, bounded by the Runtime's 16,000-byte limit.
- `--prompt-budget`: required maximum token count of the complete
  ConfigWard advisory prompt, including serialized task instructions,
  acceptance criteria and escaped context.
- `--kind`: optionally restrict the memory snapshot to one record kind.
- `--limit`: maximum selected records (1–100, default 20).
- `--keep RECORD_ID`: repeat to require complete existing records from
  the selected project and kind, even if they do not match the query.
- `--dedupe`: explicitly omit optional records with exactly equal kind,
  title and body to a record already selected. Mandatory IDs are never
  deduplicated. Different timestamps and IDs may carry provenance, so
  inspect the omissions before use.
- `--prefer-coverage`: optionally favor records covering distinct query terms
  not yet present in the selected records. This can diversify lexical context
  under a tight record or token budget. Mandatory records count first.
- `--model-dir`: optional reviewed local Sentence Transformers model
  directory. Install the separate semantic extra when needed. The
  embedding threshold is set by `--min-score` (default 0.25).

The default lexical ranking uses canonically normalized (Unicode NFC),
case-folded word/number tokens, prioritizing an exact normalized phrase,
then distinct term overlap and title overlap. Canonically equivalent
spellings match, but accents are not stripped and compatibility
characters are not folded by normalization. Stored records, exact
record deduplication and serialized payloads retain the original text.
It is not language-specific stemming or a relevance guarantee. With a local embedding model, reciprocal rank
fusion combines lexical and semantic ranks. The scorer uses the same
bounded local semantic engine documented in [Memory](memory.md).
No automatic model download or network call is requested.

Selection starts with mandatory records in ID order, then tries ranked
candidates in deterministic order by default. With `--prefer-coverage`, it
tries the candidate matching the most still-uncovered distinct query terms,
using original rank to break ties. Only successfully selected records add
coverage; a rejected candidate never does. After all terms are covered,
or none of the remaining candidates covers another term, original rank
breaks ties, including for semantic-only candidates. The optional report
contains counts of distinct and covered terms, not their text. This is a
lexical diversity heuristic, not a guarantee of better relevance or fewer
provider-billed tokens. It retains complete records without
rewriting or truncating their bodies. Both exact context bytes and
token counts of the entire assembled Runtime prompt are checked for
each candidate. The same prompt builder is used by Runtime. The
operation fails if the envelope or mandatory records exceed either
budget. Greedy selection is not a globally optimal relevance solution.

The report contains task/schedule binding, chosen records, candidate
ranks and selection/omission reasons, tokenizer and payload digests,
measured full prompt tokens, and the token count of the same task
prompt with no memory context. The latter is a reference overhead,
not an all-record baseline or an asserted savings figure. Records
outside the search/mandatory candidate set are counted among the
considered snapshot but not automatically disclosed.

### Context preparation work counts

Each candidate is serialized once for its byte-budget check. If it fits,
the exact same serialized text is used to assemble and tokenize the full
Runtime prompt. No token estimates are substituted, and extraction still
independently rebuilds and validates the payload and prompt.
A synthetic regression test with one mandatory record, eight fitting
candidates and one oversized candidate compares the former duplicate
serialization path (18 calls) with the optimized path (10 calls), requiring
identical reports and tokenization work counts. This is a deterministic
operation-count check, not a measured wall-clock speedup or a claim of
reduced provider token usage.

Coverage-aware selection reuses query-term intersections from the lexical
ranking pass, including empty intersections for mandatory or semantic-only
records. It does not normalize the same record text again. When only one
ranking has matches, its existing order is equivalent to reciprocal rank
fusion; the fraction calculations and second sort are skipped. Hybrid
retrieval with two nonempty rankings still uses exact fractional fusion.
These optimizations are local to one preparation and preserve selection,
coverage counts, and full prompt validation.

## Extract the exact reviewed context

Do not rerun retrieval merely to obtain the selected payload. Extract
it from the reviewed report with the same plan, task and tokenizer:

~~~sh
python -m configward_context extract workflow.json task-1 context-report.json --tokenizer /absolute/path/to/tokenizer.json > task-context.json
~~~

Extraction validates the current task handoff, selected record structure,
mandatory IDs, byte and token budgets, and recomputes the payload and
full prompt digests. It does not open the memory database or recompute
retrieval. The report is not signed; a party capable of rewriting all
fields can fabricate it. Local tokenizer, memory-context export and prepared
report reads use the shared bounded snapshot reader: linked/nonregular files,
oversized inputs and detected changes during opening or reading are refused.
Use trusted, stable directories; this is not a filesystem sandbox or a
complete defense against concurrent path changes. Regenerate after changes to memory or task
requirements. The explicit local artifact represents a past snapshot,
not a live query.

Supply the extracted file to the existing supervised Runtime:

~~~sh
python -m configward_runtime preview workflow.json task-1 --codex /absolute/path/to/codex --context task-context.json
~~~

The Runtime checks the task/phase/schedule/ticket binding of recognized
prepared task-context JSON and rejects a stale binding. It continues
to support ordinary text context; this binding is not authentication
or a replacement for review. Review the exact Runtime prompt and
provider configuration before any invocation. Context preparation and
extraction do not authorize a model call; normal Runtime digest
approval is still required. Do not send sensitive records merely
because they fit a budget.

The measured token count is for the exact UTF-8 prompt text that
ConfigWard prepares using the selected tokenizer (without added
special tokens). It excludes provider message framing, system
instructions, tools, hidden context, reasoning and billing. The
tokenizer must be selected by the user; no claim is made that it
matches a proprietary provider's accounting. Real semantic quality
and actual provider usage require separate evaluation.

Both commands emit output to stdout and return 2 for invalid input or
infeasible budgets. No source, memory or workflow files are modified.
The installed-package CI runs synthetic memory tests and a locally
trained tokenizer integration test without provider calls. No
independent model-quality result is claimed.
