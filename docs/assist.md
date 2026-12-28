# Unified task intelligence (source preview)

Use a single explicit task request to select the applicable local check or
supervised preview. This is deterministic goal selection, not a language
model, general command runner, automatic intent detection or autonomous
development. It does not retrieve memory, invoke agents, seal evidence,
write configuration copies, execute tests or advance workflows.

Install the verified [0.5.1a7 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a7)
wheel or use a reviewed development checkout. The command is absent from
the already published 0.4.0 PyPI package.

~~~sh
configward --tool assist request.json
# Equivalent standalone entry point:
configward-assist request.json
~~~

Every request is strict JSON with format configward-assist-request-v1,
a goal, and exactly that goal's required fields plus any explicitly
documented optional field. All selected input/output paths inside the
document must be explicit absolute local paths. Select trusted stable
directories and files. Relative paths, unknown fields, ambiguous
JSON and oversized request files are rejected. The request itself may be
specified with a relative path on the command line. On Windows, Assist
rejects explicit UNC paths (including extended UNC), device namespaces
and extended-length namespaces, even when they name a local drive.
Use conventional drive paths such as `C:\review\request.json` instead.
This lexical check runs before opening the request or any selected path,
including executable, context, prepared report and tokenizer paths inside
an advisory spec. It does not probe drives or prove that a mapped drive,
current directory, parent link or underlying filesystem is physically
local. Standalone commands retain their existing path contracts.

## Goals

| Goal | Required fields besides format and goal | Tool selection |
| --- | --- | --- |
| review | file, checks | Doctor, Risk or both |
| reconcile | reference, target, from, to, allow_target_extra, copy | Compare, or verified migration preview |
| repair | file, copy | Self-Healing preview |
| advisory | plan, policy, spec | Intelligent Orchestrator preview |
| quality | policy, evidence, revision, reports, workflow | Quality Gate check |

### Try Assist from a source checkout (Windows, macOS or Linux)

From the root of a reviewed source checkout, use the bundled synthetic
example instead of your own configuration. Save this short Python script
under a new filename (for example `assist-demo.py`) and run it using
`python assist-demo.py` from the checkout root. On Windows,
`py -3 assist-demo.py` also works if the Python launcher is installed.

~~~python
import json
from pathlib import Path
import subprocess
import sys
import tempfile

with tempfile.TemporaryDirectory(prefix="configward assist ") as temp:
    request = Path(temp) / "request.json"
    configuration = Path("examples/portable/.mcp.json").resolve()
    request.write_text(json.dumps({
        "format": "configward-assist-request-v1",
        "goal": "review",
        "file": str(configuration),
        "checks": "both",
    }), encoding="utf-8")
    subprocess.run([sys.executable, "-B", "-S", "configward.py",
                    "--tool", "assist", str(request)], check=True)
~~~

Python resolves the example path on your operating system and escapes
Windows backslashes when writing the JSON; no hand-edited absolute path
or shell-specific quoting is needed. The source command runs without
installed optional dependencies (`-S`). The temporary request is removed
when the script exits. This checks only the bundled example and does not
modify it, launch an MCP server or contact a remote endpoint.

Expected result: a JSON report with `tools` equal to `["doctor", "risk"]`,
`status` equal to `"clear-within-scope"`, and exit code 0. This is a
local demonstration, not a certificate of server compatibility or safety.

### Review one configuration

~~~json
{
  "format": "configward-assist-request-v1",
  "goal": "review",
  "file": "/absolute/project/.mcp.json",
  "checks": "both"
}
~~~

Choose diagnosis, risk or both. By default, review is restricted to a
supported configuration filename (strict JSON, editor JSONC, Codex TOML
or Gemini JSON), never a directory. In the reviewed development source,
the review goal alone accepts an optional `input_kind` to explicitly
select the existing parser for one custom-named configuration fragment:

~~~json
{
  "format": "configward-assist-request-v1",
  "goal": "review",
  "file": "/absolute/project/codex-mcp-preview.toml",
  "checks": "both",
  "input_kind": "codex-toml"
}
~~~

Allowed values are `mcp-json`, `vscode-jsonc`, `codex-toml` and
`gemini-json`, matching Scanner, Doctor and Risk's `--input-kind`.
An explicitly selected kind must agree with any recognized filename
before and after trusted-parent resolution. Linked, reparse-point,
nonregular, unreadable and oversized selected files are rejected.
This does not broaden discovery, add new parsers, or extend the separate
repair/migration copy scope. Other goals still reject the field. The
published 0.5.1a7 GitHub wheel includes this optional field; the earlier
0.5.1a6 wheel predates it, so omit it there.

Both checks use one bounded file snapshot and one initial configuration
inspection. Doctor can inspect a proposed repaired candidate; Risk
separately parses the same captured text. This saves an initial file read
and scan relative to running Doctor and Risk separately. It is not a
measured wall-clock speedup. Risk-only reports include prerequisite
diagnostic codes. Incomplete risk coverage is never treated as clear.

### Compare or prepare migration

~~~json
{
  "format": "configward-assist-request-v1",
  "goal": "reconcile",
  "reference": "/absolute/project/.mcp.json",
  "target": "/absolute/project/.codex/config.toml",
  "from": "claude",
  "to": "codex",
  "allow_target_extra": true,
  "copy": null
}
~~~

Use null copy for comparison only (Claude, Codex or VS Code). The tool
does not run an additional generic scan. To request preparation of a
separate verified portable migration, supply an absolute copy path.
Only Claude-to-Codex migration is supported, and allow_target_extra
must be true because the migration always preserves target-only
definitions. Unsupported direction/scope blocks without opening the
configuration files. No comparison fallback or server deletion occurs.
The migrator already compares the original and candidate when changes
are required; the unified command does not add another comparison.
See [comparison](compare.md) and [migration](migration.md).

For repair use goal repair with file and copy paths. Only the supported
strict JSON trailing-comma repair is attempted. A ready report contains
the original module's preview and approval digest, not permission to
export. Use the existing [Self-Healing](self-healing.md) or migration
export and verification commands only after explicit human approval.

### Advisory and quality

For advisory, provide absolute paths plan, policy and spec to the
existing [orchestrator](orchestrator.md) inputs. The result is its exact
preview, including private task text and context if ready. No implicit
advisory fallback or run command is available here.

For quality, provide the existing [Quality Gate](quality-gate.md)
policy and evidence JSON paths, the expected full Git revision, a
reports object mapping check IDs to report paths, and workflow (a
selected plan path or null). The gate checks the existing manifest and
current evidence. It does not reseal artifacts, run tests or authenticate
their origin.

## Results and limits

The report lists the selected tool(s), reason for selection, status
and the native result(s). The wrapper does not approve any operation.

The published 0.5.1a6 alpha introduced `next_step`, retained in 0.5.1a7,
for completed supervised migration or repair previews. It distinguishes
`review-candidate`, `choose-new-path-or-verify-approved-copy`,
`check-destination-access`, `no-copy-needed` and `manual-review`.
This is advice derived from the native report, not approval or a
guarantee of export. An occupied path can still have a valid reviewed
candidate; never overwrite it. The nested report, its approval digest
and existing status/exit-code contracts stay unchanged.
Before opening the selected files, unsupported copy requests also return
`next_step`: `request-comparison-only` (submit a new request with `copy`
set to null), `preserve-target-extras-or-compare` (explicitly opt to
preserve all target-only definitions, or request comparison), or
`choose-supported-repair-or-review` (choose a genuinely supported repair
input, or a separately requested read-only review of a supported format).
These blocked reports contain no native result and select no tool; the
original request is not edited, retried or automatically redirected.

An invalid input or failed native tool does not silently select a
different tool. Exit 0 means clear-within-scope or ready-for-review;
1 means findings or blocked; 2 means incomplete or invalid input.
A clear report is not a security or runtime compatibility verdict,
nor proof of test provenance. Reports may contain private identifiers
and advisory prompts; keep them local and review before sharing.
The old standalone commands remain unchanged.

Tests check one-read shared inspection, exact native report equivalence,
scope selection, unchanged input files, refusal of unsupported copy
requests, stale evidence and the absence of agent/network invocations.
They do not measure provider usage, independent task success or cost.
