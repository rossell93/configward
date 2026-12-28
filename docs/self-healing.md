# Supervised Self-Healing (source preview)

The first self-healing operation is deliberately narrow: remove invalid
trailing commas from an explicitly selected strict JSON configuration.
It reuses the existing Doctor candidate detector, core configuration
checks, MCP risk heuristics, and bounded Quality Gate file reader. It
does not ask a model to rewrite files or try arbitrary repairs.

The original is never overwritten. ConfigWard can create a separately
approved new copy only when the exact candidate has no findings from
the supported configuration checks **and** a complete static MCP risk review.

## 1. Diagnose and preview

If the goal is specifically to prepare a comma-only copy for review, start
with `configward_heal preview`: it already inspects the original and the
candidate. Use [Doctor](doctor.md) separately when you need explanations
and read-only diagnosis. A Doctor coordinate plan is not a Heal approval;
additional configuration or risk findings can still block a copy. A
[synthetic paired pilot](../bench/core-ux-01/README.md#repair-preview-pilot)
observed identical Heal reports with one invocation rather than two for
this explicit goal, not an independent usability or security evaluation.

Choose a trusted local project and a separate review directory that
already exists. The destination must use the same supported filename
and configuration kind as the source. For example, on a POSIX-compatible
shell:

~~~sh
mkdir review
python -m configward_heal preview project/.mcp.json review/.mcp.json
~~~

Supported inputs are the strict JSON MCP configuration filenames and
Gemini's .gemini/settings.json. The latter requires an existing separate
review/.gemini parent directory. VS Code JSONC, TOML and Markdown are
not repaired by this module.

The report contains diagnostic codes, proposed comma coordinates,
candidate diagnostics, risk coverage and codes, byte lengths and
SHA-256 digests. It never includes configuration values or a full-file
diff. Coordinates are one-based physical lines and Unicode code-point
columns in the decoded original, excluding an optional UTF-8 BOM. The
earlier published 0.5.1a6 alpha uses LF/CRLF line breaks; the published
0.5.1a7 GitHub alpha and current source also count lone CR in CR-only and
mixed-newline text.

The possible preview statuses are:

- ready-for-review: the exact comma-only candidate passed supported
  checks and a complete static risk review without findings.
- no-repair-needed: the original already passes those checks and no
  repair is proposed.
- blocked: a safe candidate cannot be proposed under these rules.

The `destination_check` field, introduced in the published 0.5.1a6 alpha
and retained in 0.5.1a7, reports `not-present`, `occupied` (including a directory or
dangling symlink), or `unknown` when metadata cannot be checked.
This point-in-time observation is read-only and outside the approval
digest. If occupied, use a fresh review path and preview again, or use
verify for an already-approved copy. Export still independently refuses
overwriting an existing destination.

A repair removes only trailing comma characters outside strings.
It preserves the original UTF-8 BOM, newline style, spacing, strings
and all other bytes. Duplicate keys, comments, other invalid syntax,
remaining configuration findings, incomplete risk coverage and any
static risk finding block export. Recognized credential patterns also
block repair. This is intentionally conservative; do not remove warnings
or credentials merely to force a candidate to be exported.

## 2. Approve a new copy

Review the original file and proposed coordinates independently. If
you accept the exact preview, use its approval digest:

~~~sh
python -m configward_heal export project/.mcp.json review/.mcp.json --approve COPY_PREVIEW_DIGEST
~~~

The digest binds the source and candidate bytes, proposed coordinates,
check results, and canonical source/destination paths. The export recomputes
the preview and refuses a stale or mismatched approval. If earlier CR-only
or mixed-newline coordinates have changed, obtain a fresh preview and
approval; unchanged candidate bytes do not make a stale digest valid.
ConfigWard writes a private
temporary file in the review directory, flushes it to disk, and compares
its bytes with the approved candidate before publishing the destination.
If another writer has claimed the destination, that entry is preserved.
On POSIX, the copy is created with private permissions (0600, subject
to umask). On other platforms, use a private review directory with
appropriate access controls.

On Windows, publication uses a same-directory rename that requires an
unused destination name. On POSIX, the review filesystem must support
hard links. ConfigWard links the completed file into place and removes
its temporary name. It rereads the published copy before reporting
success.

A write or check that fails before publication leaves the destination
available for retry, provided another writer has not claimed it. If the
process is killed, a temporary file with the prefix `.configward-heal-`
can remain in the review directory. On POSIX, if both names refer to the
same file, the single-link check will refuse verification until the
temporary name is removed. After an interruption, confirm the export has
stopped and identify its temporary file before removing it. If the
destination exists, run the verification command below.

## 3. Verify independently before manual installation

~~~sh
python -m configward_heal verify project/.mcp.json review/.mcp.json --approve COPY_PREVIEW_DIGEST
~~~

Verification recomputes the candidate from the current source, checks
the original approval and compares the selected copy's exact bytes.
An altered original or copy fails verification. Review the intended
client's schema and actual behavior separately before choosing to
install any configuration yourself. ConfigWard does not install or
activate the candidate.

Exit codes: 0 means preview ready/no repair needed, or copy verified;
1 means the preview is blocked; 2 means invalid input, approval,
I/O failure or failed verification. No source file, existing destination,
workflow, model settings or MCP server is changed or executed.

## Boundaries

This is copy-only deterministic configuration repair, not general
autonomous code healing, test repair, dependency remediation or a
complete security scanner. A finding-free static review does not
prove safety, absence of credentials, integrity of configured packages
or compatibility with the actual client. The approval digest is a
consistency check, not a signature or access-control boundary.

Use stable, trusted directories. The bounded reader checks leaf
identity; canonical path checks and exclusive creation do not provide
an OS sandbox against malicious concurrent directory changes.
The operation never invokes configured commands, starts an agent,
or contacts a provider. The regression tests use synthetic files and
are included in the installed-package CI verification.
