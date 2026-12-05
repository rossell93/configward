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
