# Safe first run

The two MCP fragments under `examples/portable` use a placeholder executable (`demo-server`) and a reserved example domain (`example.invalid`). They are synthetic inputs for ConfigWard only, not working server configurations. Do not copy them into an agent's active configuration or launch the placeholder command.

From a reviewed source checkout, with Python 3.11 or later, run the
scanner directly **without installing a package**:

~~~sh
python configward.py examples/portable --strict --require-coverage
~~~

On Windows, `py -3.12` may replace `python`. A development source checkout
can include commands not present in the frozen GitHub pre-release or the
separately published PyPI package. See the
[installation guide](../docs/installation.md) for the recorded versions.

Expected output:

~~~text
2 file(s) checked; 0 finding(s).
Coverage complete: 2/2 attempted file(s) read.
~~~

Convert either fragment without modifying the inputs:

~~~sh
python configward_convert.py --from claude --to codex examples/portable/.mcp.json
python configward_convert.py --from codex --to claude examples/portable/.codex/config.toml
~~~

The output is a configuration fragment printed to standard output. Review it before any real-world use. The tool does not launch a server or verify connectivity.

## Compare two existing configurations without editing either

The portable reference and target examples initially match. From the same
source checkout, with no installation or extra Python dependencies:

~~~sh
python configward_compare.py --from claude --to codex examples/portable/.mcp.json examples/portable/.codex/config.toml
~~~

The JSON report has `status: "match"` and two matching servers; the exit code
is 0. **A clean scanner result does not mean two clients agree.** To see the
difference, copy the example Codex file into your own temporary `.codex`
directory, change only `demo-server` to `changed-demo-server`, and compare
that copied file with the unchanged reference. It reports `status: "drift"`,
the changed `command` field, and exit code 1. The input files are never
modified. If you also rescan the disposable directory, keep the target at
`scratch/.codex/config.toml`, not `scratch/config.toml`. Run:

~~~sh
python configward.py scratch --strict --require-coverage
~~~

Expect one file checked/read and complete coverage. A copy directly under
`scratch/config.toml` is not discovered by this directory scan; with required
coverage it reports `no_supported_files` and exits 2. Compare can still
inspect the explicitly selected copy. Coverage is not equivalence. An invalid
or unsupported selected entry may instead give exit code 2
(incomplete/invalid), **not** a match. Keep these examples synthetic;
the comparison never launches or contacts the placeholder MCP servers.
See [comparison scope and exit codes](../docs/compare.md).

Try editing a **copy** of one fragment to give a server a numeric command or an array containing a non-string argument. Run the checker again and compare the findings. Never include a real credential in an example.

The same portable subset can be tried in the [browser converter](https://rossell93.github.io/configward/#converter). Questions and reproducible feedback are welcome in [GitHub Issues](https://github.com/rossell93/configward/issues/1).


## Review a synthetic VS Code editor fragment from a checkout

This source-checkout example exercises the explicit VS Code JSONC converter
source, custom-filename review and Assist request in one local workflow. It
requires a reviewed source checkout and Python 3.11 or later. The complete
feature set is in the published GitHub 0.5.1a7 pre-release; the recipe below
calls source files, so use the matching `v0.5.1a7` checkout or a reviewed
source revision. The earlier GitHub 0.5.1a6 and recorded PyPI 0.4.0 packages
do not provide this complete workflow.

The bundled [editor fragment](vscode-review/editor-review-fragment.jsonc)
contains only the same two inert definitions as the portable examples, written
as editor JSONC with comments and trailing commas. It is intentionally outside
`examples/portable`, so the original first-run scan still checks exactly two files.
The custom filename is explicitly selected; directory discovery is unchanged.

Save the following recipe in a new local Python file (for example
`editor-review-demo.py`) and run it with Python **from the root of the source
checkout**. It uses only bundled synthetic data, creates new output names in a
private temporary directory, reviews each generated fragment without editing
it, and cleans up the temporary directory before reporting success. It stops
on any failed command or unexpected report. No package installation, server,
network request, agent invocation or active configuration is involved.

~~~python
import json
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path.cwd().resolve()
source = root / "examples/vscode-review/editor-review-fragment.jsonc"


def run(script, *args):
    result = subprocess.run(
        [sys.executable, "-B", "-S", str(root / script), *map(str, args)],
        cwd=root, capture_output=True, encoding="utf-8", check=True, timeout=30,
    )
    return result.stdout


def scan_fragment(path, kind):
    report = json.loads(run(
        "configward.py", path, "--input-kind", kind,
        "--strict", "--require-coverage", "--json",
    ))
    summary = {
        **report["coverage"],
        "findings": len(report["findings"]),
        "coverage_complete": report["coverage_complete"],
    }
    if (report["coverage_complete"] is not True
            or summary != {"files_checked": 1, "files_read": 1,
                           "findings": 0, "coverage_complete": True}):
        raise RuntimeError("Unexpected local scan result.")
    return summary


source_scan = scan_fragment(source, "vscode-jsonc")
targets = []
with tempfile.TemporaryDirectory(prefix="configward-review-") as directory:
    scratch = Path(directory).resolve(strict=True)
    for target, filename, kind in (
        ("claude", "claude-mcp-preview.json", "mcp-json"),
        ("codex", "codex-mcp-preview.toml", "codex-toml"),
    ):
        fragment = scratch / filename
        run("configward_convert.py", "--from", "vscode", "--to", target,
            source, "--output", fragment)
        scanned = scan_fragment(fragment, kind)
        request = scratch / (target + "-request.json")
        with request.open("x", encoding="utf-8") as stream:
            json.dump({
                "format": "configward-assist-request-v1",
                "goal": "review",
                "file": str(fragment),
                "checks": "both",
                "input_kind": kind,
            }, stream)
        reviewed = json.loads(run("configward.py", "--tool", "assist", request))
        diagnosis = reviewed["result"]["diagnosis"]
        risk = reviewed["result"]["risk"]
        if (reviewed["tools"] != ["doctor", "risk"]
                or reviewed["status"] != "clear-within-scope"
                or diagnosis["diagnostics"]
                or risk["coverage_complete"] is not True
                or risk["findings"]):
            raise RuntimeError("Unexpected Assist review.")

        compared = json.loads(run(
            "configward_compare.py", "--from", "vscode", "--to", target,
            source, fragment,
        ))
        if (compared["status"] != "match"
                or compared["coverage_complete"] is not True
                or compared["summary"]["matching"] != 2):
            raise RuntimeError("Unexpected literal comparison.")
        targets.append({
            "format": target,
            "scan": scanned,
            "assist": reviewed["status"],
            "risk_coverage_complete": risk["coverage_complete"],
            "comparison": compared["status"],
            "matching_servers": compared["summary"]["matching"],
        })

print(json.dumps({"source": source_scan, "targets": targets}, indent=2))
~~~

Expect one file read with complete coverage and no findings for the source and
each output, both Assist reviews marked `clear-within-scope`, and both literal
comparisons marked `match` with two matching servers. The output filenames and
Assist requests are only temporary review material, not installation targets.

A match or complete coverage is not proof of client compatibility, safety,
connectivity or permission equivalence. The converter refuses additional
editor settings instead of stripping them, including inputs, environment or
header maps and sandbox policies. This is not a native Copilot migration.
Consult the [conversion scope](../docs/conversion.md#explicit-vs-code-editor-source-development-checkout)
before reviewing another explicitly selected fragment.

## Optional free AI API demonstration

The [opt-in free API example](free-ai-api.md) shows a small Groq/OpenRouter
request with disabled-by-default networking and explicit cross-provider
fallback. It is **separate** from ConfigWard's Router and supervised Runtime,
makes no API call without `--execute`, and has synthetic no-network tests.
No credentials or real business/customer information belong in the repository.
