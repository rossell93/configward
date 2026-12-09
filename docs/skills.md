# ConfigWard Skills (development preview)

Validate selected Agent Skills requirements locally. The command uses an
optional PyYAML dependency; the original scanner, converter, Doctor and Risk
remain standard-library-only.

Install from a reviewed development checkout:

~~~sh
python -m pip install ".[skills]"
configward-skills ./skills
configward-skills ./skills/my-skill/SKILL.md --json
configward-skills ./skills --strict
configward-skills --list-rules
~~~

The published 0.3.0 distribution does not yet include this command.

## What is checked

- YAML front matter and duplicate mapping keys; bounded event/node parsing
  without constructing arbitrary objects.
- Required name, directory match, and description constraints.
- Optional compatibility, metadata, license and allowed-tools shape.
- Review warnings for nonstandard fields, broad tool tokens, empty bodies,
  duplicate skill names and the 500-line readability guideline.
- Simple inline relative Markdown link targets and recognized credential
  patterns. No reference content is read; no command or script is executed.

These checks are informed by the [Agent Skills specification](https://agentskills.io/specification).
Recommendations are not presented as mandatory format requirements.
Client-specific extensions and permission semantics need manual review.

## Recommend a bounded skill set

Select a directory and explicitly list the candidate files, relative to that
root. This does not discover installed skills or read unselected files.

~~~sh
configward-skills ./skills --recommend "review test risks" --candidate configward/SKILL.md --max-selected 3 --byte-budget 16000
~~~

The JSON report uses the same bounded metadata and simple-link validation.
Only fully reviewed candidates without findings are eligible. Duplicate
names within the selected set are withheld for manual resolution. Ranking
uses NFC-normalized, case-folded distinct word overlap in names and
descriptions (not instruction bodies). A small fixed English/Spanish list of
common function words and Skill boilerplate (such as `the`, `para`, `use`
and `when`) is excluded from query scoring. `distinct_query_terms`,
`covered_query_terms` and candidate `matched_terms` count the remaining
terms; a valid query containing only excluded words returns `no-selection`,
after candidate validation. This is a lexical heuristic, not language detection,
translation or a semantic model. Prefer the candidate covering the
most remaining query terms; ties prefer name matches, then smaller files,
then relative path. Stop at the count or byte budget, or when no fitting
candidate contributes another term. Query text, descriptions and body text
are not included in the report. Relative paths may still be sensitive.

Select at most 64 candidate files, with a nonsecret query of at most 1024
UTF-8 bytes. `--max-selected` defaults to 3 and `--byte-budget` to 16000;
the latter counts exact original SKILL.md bytes only, including metadata,
not linked resources or provider tokens. Recommendation exit code 0 means
a valid proposal, even when nothing is selected; 2 means invalid inputs.
It does not establish semantic relevance, functional equivalence, actual
client compatibility, permissions or safety. No skill is installed,
loaded or executed. Review the selected files before use.

Standalone `C++` and `C#` spellings are distinct lexical terms rather than
aliases of `C`; ordinary punctuation remains a word separator. This narrow
rule is not language detection and does not infer versioned or abbreviated
language names.

### Optional explicit query scope

A Skill author can declare one required lexical term in existing string-valued
metadata. This is a ConfigWard recommender convention, not a native host rule:

```yaml
metadata:
  configward-required-query-term: "MCP"
```

The term must contain 2–64 ASCII letters or digits and must not be a common
function word excluded by the ranker. Matching is case-insensitive against
whole query terms. A missing term yields `scope-mismatch` and prevents that
candidate from being selected, even if its description shares other words
with the query. A match does not bypass ordinary ranking, validation, count
or byte limits. Invalid scope strings are reported as `SKILLS_QUERY_SCOPE`
and withhold the candidate; non-string metadata retains the existing
`SKILLS_METADATA` validation. The required term is not included in reports.
Existing Skills without this field retain their previous behavior.

For example, an opt-in MCP specialist can require `MCP` so that generic
requests about JSON or price comparisons do not suggest it. This conservative
rule can also omit relevant tasks that do not mention the required term.
The caller must establish the task scope, permissions and relevant candidate
set before recommending anything. The rule does not understand intent,
negation, translation or native host discovery and must not grant authority.
The bundled Skills have not been changed to opt into this convention.

## Boundaries

The validator uses safe YAML parsing and node inspection, without constructing
Python objects from YAML. It declines anchors, aliases, explicit tags, overly
large headers and deeply nested metadata. YAML scalar resolution follows
PyYAML SafeLoader (quote values such as yes, no and numeric-looking metadata
when text is intended). It checks a deliberately limited subset of Markdown
links: simple inline links outside recognized fenced/inline code. It does not
parse all CommonMark features, follow reference chains, resolve variables,
check remote URLs, validate script behavior or measure instruction quality.

Local links are checked using path metadata only. Absolute paths, traversal,
symbolic links and Windows reparse points are not followed. Run on a trusted
local checkout; concurrent filesystem changes are outside the guarantees.
Discovery ignores the standard ConfigWard dependency/build directories and
link-like directories. The report never prints YAML values or link targets;
relative filenames may still be sensitive.

Exit codes: 0 means no errors at the selected policy, 1 means errors or
warnings under strict mode, 2 means invalid arguments, missing dependency,
no skills found or incomplete review. A complete review means the supported
checks ran, not that the skill is secure, useful or compatible with every
agent.

The tests cover valid and invalid YAML, aliases/tags, resource limits,
metadata, link scope, redaction and read-only behavior. They are regression
tests, not an independent benchmark or certification.
