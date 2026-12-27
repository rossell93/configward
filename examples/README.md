# Safe first run

These two MCP fragments use a placeholder executable (`demo-server`) and a reserved example domain (`example.invalid`). They are synthetic inputs for ConfigWard only, not working server configurations. Do not copy them into an agent's active configuration or launch the placeholder command.

From a reviewed source checkout, with Python 3.11 or later, run the
scanner directly **without installing a package**:

~~~sh
python configward.py examples/portable --strict --require-coverage
~~~

On Windows, `py -3.12` may replace `python`. The source checkout is the
development 0.5.1a4 alpha candidate and may differ from the frozen GitHub pre-release;
a separately installed PyPI package can have
different commands. See the [installation guide](../docs/installation.md).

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


## Optional free AI API demonstration

The [opt-in free API example](free-ai-api.md) shows a small Groq/OpenRouter
request with disabled-by-default networking and explicit cross-provider
fallback. It is **separate** from ConfigWard's Router and supervised Runtime,
makes no API call without `--execute`, and has synthetic no-network tests.
No credentials or real business/customer information belong in the repository.
