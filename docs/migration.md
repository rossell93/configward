# Verified portable MCP migration (source preview)

The first paired pilot showed a real gap: the target had a stale URL and
missing definitions, despite passing strict syntax checks. The compare
command now detects this drift. The migration command additionally
prepares a separate, verified Codex TOML candidate from an explicit
Claude JSON reference.

Use the verified [0.5.1a7 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a7)
wheel or a reviewed checkout matching the documented features. The original
0.5.0 pre-release supports reviewed migration, but not fresh targets without an
MCP mapping. This command is not in the PyPI 0.4.0 package. Select existing
trusted local files and a separate existing review directory. When your specific goal is a migration preview, run `preview`
directly: it already compares the selected entries and validates the proposed
candidate. A [local synthetic usability pilot](../bench/core-ux-01/README.md)
observed identical preview results with one invocation rather than scan,
compare, then preview. Do not treat this as a replacement for a separately
requested diagnosis, risk review, or read-only comparison. In this example,
the target and output use the same filename:

~~~sh
mkdir review
configward --tool migrate preview .mcp.json .codex/config.toml review/config.toml
configward --tool migrate export .mcp.json .codex/config.toml review/config.toml --approve COPY_PREVIEW_DIGEST
configward --tool migrate verify .mcp.json .codex/config.toml review/config.toml --approve COPY_PREVIEW_DIGEST
~~~

The standalone configward-migrate entry point is equivalent. Preview
reports missing/different entries, counts of preserved settings and SHA-256
digests. Review the reference, proposed changes, target and output location
before approving. No raw configuration values are printed. The copy
contains the actual configuration; keep it private.

The command reuses the strict portable converter and comparator. It only
adds missing servers or replaces differing portable entries, and leaves
matching entries and target-only servers untouched. The source's unrelated
top-level settings are intentionally not migrated. Since the published 0.5.1a5 alpha
(not in the earlier published wheels), the target may be a
fresh Codex TOML file without MCP settings; migration adds the missing mapping
only in the reviewed copy. An existing mapping must be valid; competing client maps
and malformed mappings still require manual review. For every replacement,
the old definition must be a unique flat unquoted [mcp_servers.NAME] table
that can be parsed in
isolation. Complex layouts, ambiguous splices, multiline TOML string
delimiters, unsupported selected client options, dynamic placeholders and
nonempty environment/header maps require manual migration. It never
migrates credential or permission settings. Target-only options may remain
as they are; they are not approved or independently verified for security.

The candidate must parse to exactly the complete intended TOML document
with strict type comparison. This verifies all unrelated settings and
target-only server values, not just the migrated subset. It must also
match the reference using the comparator and pass the core supported
configuration checks. Unmodified text outside changed table spans is
preserved, and added tables are appended. Replaced tables may lose
internal comments and formatting. Blank lines and comments at table
boundaries are retained. The candidate is not a general TOML editing
engine; conservative refusals are expected.

A ready-for-review preview binds both original files, the candidate,
the selected output path and the approval-bound report to a digest. Export
recomputes those values, stages the exact bytes, verifies them and
publishes only a new file without overwriting an existing destination.
Verify recomputes the original approval and checks the published bytes.

The `destination_check` field, introduced in the published 0.5.1a6 alpha
and retained in 0.5.1a7, reports `not-present`, `occupied` (including a directory or
dangling symlink), or `unknown` when metadata cannot be checked.
This read-only observation is not part of the approval digest and is
not a guarantee that export will succeed. If occupied, choose a new
review path and preview again, or use verify for an already-approved copy.
Export still independently refuses to overwrite an existing destination.
A no-change preview needs no export. Neither original is edited.
No client is launched, no credentials resolved and no network request
is made. Static agreement and syntax are not a security or runtime
compatibility guarantee. Use a private review directory, and manually
inspect the candidate before installing it.

Exit 0 means the preview succeeded or the requested copy was verified.
Exit 2 means invalid, unsupported, stale, inconsistent or failed input.
No migration is attempted automatically. Use the existing compare tool
for review-only requests and the converter for a portable standalone
fragment. Do not use any of these commands to bypass the client's
permission controls.

The regression suite includes the shape of the first pilot migration.
The separate source-checkout script scripts/verify_migration_pilot.py
also applies this command to the original frozen fixture and runs the
original frozen file grader. That is a deterministic regression replay,
not a new live agent experiment or a measured speed comparison.
