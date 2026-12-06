# Learn from verified repairs

ConfigWard can remember that a specific trailing-comma repair produced the expected bytes. When another strict JSON configuration in the project has the same problem, you can check how often a repair of that kind has already been verified. The history grows only when you explicitly record a copy.

## Record the first example

From a checkout or an installation that includes the learning module, select a source inside your project and a separate review directory. For example, suppose `project/.mcp.json` contains the following invalid strict JSON.

~~~text
{"mcpServers": {},}
~~~

Create the destination directory and preview the repair.

~~~sh
mkdir review
python -m configward_heal preview project/.mcp.json review/.mcp.json
~~~

Read the proposed edits. If you approve them, substitute the reported `approval_sha256` for `DIGEST` in both commands.

~~~sh
python -m configward_heal export project/.mcp.json review/.mcp.json --approve DIGEST
python -m configward_learning --project project record project/.mcp.json review/.mcp.json --approve DIGEST
python -m configward_learning --project project history
~~~

`record` reconstructs the candidate from the current source, checks the approval and verifies the copy byte for byte before saving an observation. Repeating it with identical source bytes and the same configuration kind counts once, even across different paths in the project. A change to the source, approval or repaired bytes that prevents verification also prevents recording.

## Review the next occurrence

For another input under `project/other/`, choose an existing directory for its prospective copy and run the following command. The copy does not need to exist.

~~~sh
mkdir review-next
python -m configward_learning --project project recommend project/other/.mcp.json review-next/.mcp.json
~~~

The command previews the current input before consulting its project's history.

| Result | How to use it |
| --- | --- |
| `no-history` | The candidate passed the supported checks. This project has zero recorded examples for that configuration kind. Review the proposed edit on its own merits. |
| `previously-verified` | One distinct input of this kind has a verified copy. Review the current preview before approving an export. |
| `recurring` | At least two distinct inputs of this kind have verified copies. Check the configuration template or generator for a recurring trailing comma. |
| `no-match` | Read `preview_status`. A clean input needs no repair. For a blocked input, the Self-Healing preview explains which check prevented the repair. |

`recommend` and `history` are read-only. A recommendation reports evidence and guidance. Exporting still requires the approval digest for the current source, candidate and destination. Verification covers the repair's bytes and supported static checks. Compatibility with a particular running client requires separate testing.

## What the project remembers

The private project memory database keeps the configuration kind and SHA-256 digest of the original bytes for each observation. It retains the newest 512 distinct entries across both kinds, in order of first recording within the retained window. A repeat does not move its entry. An observation counts UTF-8 byte differences, including whitespace. The count therefore describes distinct inputs, which can come from the same file or incident.

History reports contain counts for strict MCP JSON (`json`) and Gemini settings (`gemini`). ConfigWard keeps the history separate from user-authored notes within the same project database. Reports omit configuration values, paths and fingerprints. The commands use the local filesystem and SQLite. The first version covers the trailing-comma operation described in the [Self-Healing guide](self-healing.md).
