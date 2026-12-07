# ConfigWard

![ConfigWard emblem](docs/logo.svg)

**Build smarter. Configure safer.**

[![PyPI](https://img.shields.io/pypi/v/rossellforge-configward)](https://pypi.org/project/rossellforge-configward/) [![Tests](https://github.com/rossell93/configward/actions/workflows/tests.yml/badge.svg)](https://github.com/rossell93/configward/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) [![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

ConfigWard provides a standalone coding-agent skill and an optional, experimental local-first CLI. The skill guides scoped development, testing and review using the agent's available tools. It requires neither Superpowers nor the ConfigWard CLI. The CLI adds checks for agent instructions, skills and MCP configuration, risk review, planning and explicit local project knowledge. Its core review tools do not require API keys or make network calls. They have no third-party runtime dependencies; advanced skill validation and the native local MCP server use optional dependencies.

To use the skill alone, start with [Install the ConfigWard skill](#install-the-configward-skill). The CLI installation below is optional for that workflow.

Resuming development of this repository in another chat? Read the
[project handoff](HANDOFF.md) and [continuity guide](docs/continuity.md).
They preserve selected project state; they do not automatically share chat history.

## Install the ConfigWard skill

The first-party [`configward`](skills/configward/SKILL.md) skill, version **0.3.0**, includes a self-contained development guide and an optional command reference for the 0.5.0 CLI. It works independently of other skills. With an agent that supports GitHub skill installation, select the intended project and ask:

> Instala el skill ConfigWard desde https://github.com/rossell93/configward, carpeta skills/configward

Use a reviewed repository revision containing that folder and install its complete contents. This request is an instruction to the hosting agent; supported installation flows and discovery depend on the client.

Alternatively, from a reviewed checkout, preview and install into one existing trusted project:

~~~sh
python scripts/install_skill.py --project /path/to/project --client codex
python scripts/install_skill.py --project /path/to/project --client codex --apply
~~~

Use `$configward` in Codex or `/configward` in Claude Code; select `--client claude` for its project installation. The installer copies five bundled resources without downloading packages or changing agent permissions. It refuses to overwrite an existing `configward` or `configward-development` skill for the selected client. Existing legacy installations keep working; see the [integration guide](docs/agent-integration.md) for migration, optional CLI checks and platform support.

For plugin hosts, the repository also provides a portable manifest and an
offline ZIP packager. See the [plugin distribution guide](docs/plugin-distribution.md).
Preparing that package does not publish ConfigWard in the ChatGPT directory.

## Interactive demo

The browser playground is available in [`docs/`](docs/). To run it locally, use `python -m http.server 8000 --directory docs` and visit `http://localhost:8000`. It checks a subset of strict MCP JSON rules without sending input to a server. Use synthetic examples, never real credentials. [Try the public browser playground](https://rossell93.github.io/configward/).

The browser also offers a [local MCP converter](https://rossell93.github.io/configward/#converter) for a narrower, MCP-only subset of the Python converter. It rejects duplicate JSON keys, unsupported TOML syntax and incompatible fields, rather than silently dropping settings. Never paste real credentials into an online tool.

## Install the ConfigWard CLI

To install the current checkout on Windows, macOS or Linux, run the following command from its root with Python 3.11 or newer. It creates a fresh `.venv` and prints the path to the verified `configward` executable.

~~~sh
python scripts/install.py
~~~

On Windows you can use `py -3.12 scripts/install.py`. On macOS and Linux you can use `python3 scripts/install.py`. Pass `--dest` to select another environment or `--wheel` to install an existing local wheel offline. [Installation guide](docs/installation.md)

For the published release, install the package from [PyPI](https://pypi.org/project/rossellforge-configward/).

~~~sh
python -m pip install rossellforge-configward
configward --version
configward .
~~~

Version [0.4.0](https://pypi.org/project/rossellforge-configward/0.4.0/) was uploaded successfully ([publication run](https://github.com/rossell93/configward/actions/runs/47582668535)). Install it reproducibly with `python -m pip install rossellforge-configward==0.4.0`, or install the optional skills extra with `python -m pip install "rossellforge-configward[skills]==0.4.0"`. The project remains experimental.

This checkout prepares **0.5.0 (alpha)**; the existing PyPI release described above remains 0.4.0 until the separate publishing workflow succeeds. To try the prepared code now, install from a reviewed checkout or its validated CI wheel. The 0.5.0 package includes the fifteen unified commands and advanced `python -m` modules documented below. See the [tool reference](docs/tools.md) for optional dependencies and the [changelog](CHANGELOG.md) for changes. Experimental agent features remain supervised; the competitive study has no live results.

Or clone the repository and install locally with `python -m pip install .`. See [the publishing guide](PUBLISHING.md) for release instructions. No installation is needed to run `python configward.py .` from a checkout.

## One entry point, fifteen tools in the development checkout

From a reviewed 0.5.0 checkout:

~~~sh
python -m pip install ".[skills]"
configward --tools
configward --tool doctor . --json
configward --tool risk . --fail-on medium
configward --tool dashboard . --skills > configward-report.html
configward --tool benchmark run --require-exact
~~~

Existing standalone entry points remain compatible. The original `configward .` scanner syntax is unchanged; `--tool NAME` is an explicit opt-in prefix, not automatic interpretation of project paths. See the [tool reference](docs/tools.md) for names and their limitations. The compare, migrate, orchestrate and assist commands are included in the prepared 0.5.0 distribution and are not included in 0.4.0.

## Native MCP integration (0.5.0 alpha preview)

The optional ConfigWard stdio server exposes five read-only file review and rule-guidance tools to MCP clients, scoped to one explicitly selected trusted project. It uses the official Python SDK v2; install from a reviewed source checkout with `python -m pip install ".[mcp]"`. See the [MCP server guide](docs/mcp-server.md) for client configuration, limits and trust boundaries. This optional server is packaged in 0.5.0, not in 0.4.0.

~~~sh
python -m configward_mcp --project /absolute/path/to/project
~~~

The client launches this stdio process; no HTTP server is started.

## Supervised agent runtime (0.5.0 alpha preview)

The optional-use `python -m configward_runtime` adapter previews a single ready Workflow advisory task and invokes a separately installed Codex or Claude Code CLI only after an exact reviewed preview digest is provided. It uses a temporary working directory, requests provider-specific restrictions (Codex read-only sandboxing or Claude bare mode with tools disabled), and returns unverified model output for human review, never automatic workflow advancement. The companion `python -m configward_runtime_batch` supports up to four explicitly reviewed sequential calls, with stop-on-error and no automatic result sharing. The separate `python -m configward_runtime_parallel` module supports two to four approved concurrent advisory jobs in bounded waves, stops later waves on failure, and exposes redacted result summaries through the Dashboard. No live model call is made in public CI. See the [runtime guide](docs/runtime.md) for costs, configuration and security boundaries. These adapters are packaged in 0.5.0, not in 0.4.0.

## Quick start

For a safe first run, clone the repository and try the [synthetic examples](examples/README.md). From the repository root, `configward examples/portable --strict` should check two files with no findings. The placeholder server commands and endpoints are never executed.

~~~sh
configward /path/to/project --json
configward . --strict
configward . --sarif > report.sarif
~~~

Example output from a synthetic project with an empty instruction file:

~~~text
ERROR EMPTY AGENTS.md:0: Configuration is empty.
1 file(s) checked; 1 finding(s).
~~~

## Supported checks

| Files | Checks |
| --- | --- |
| AGENTS.md, CLAUDE.md, GEMINI.md | Empty files, selected possible credentials |
| SKILL.md | Basic front matter and required fields |
| .mcp.json, mcp.json, mcp_config.json, mcp-config.json, claude_desktop_config.json | JSON syntax, MCP server entries, argument and mapping shapes, transport ambiguity |
| .codex/config.toml | TOML syntax and selected MCP settings |
| .gemini/settings.json | Optional MCP server mapping |

See the [MCP client compatibility matrix](docs/mcp-compatibility.md) for discovery scope, examples and limitations.

Findings include relative paths, rule IDs and severity. JSON and SARIF 2.1.0 are suitable for CI integrations. Exit code 0 means no errors; 1 means errors (or warnings in strict mode). Invalid path arguments return 2. In the development CLI, a supported file can also be scanned directly (for example `configward .vscode/mcp.json`). A clean run is not proof of security or compatibility.

## GitHub Actions

The reusable GitHub Action is available in this repository. See the [CI integration guide](docs/ci-integration.md) for a pinned, tested example.

## MCP configuration converter (0.3.0)

Convert selected Claude Code JSON and Codex TOML entries in either direction.
The converter never launches servers or modifies configuration files, and
refuses unsupported credential and permission fields rather than silently
dropping them. See the [conversion guide](docs/conversion.md).
Install version 0.3.0 or newer from PyPI, or use a reviewed source checkout.

~~~sh
configward-convert --from claude --to codex .mcp.json
~~~

## Cross-client MCP comparison (0.5.0 alpha preview)

The first paired pilot showed that valid syntax can still hide an obsolete server URL. Use `configward --tool compare --from claude --to codex .mcp.json .codex/config.toml` to compare supported literal server settings, including ordered arguments, environment maps and HTTP headers. VS Code JSONC is also supported. Reports expose field categories, not values; unsupported selected entries remain unassessed. Target-only servers may be excluded explicitly. No file is changed and no server is launched. See the [comparison guide](docs/compare.md).

## Verified portable MCP migration (0.5.0 alpha preview)

Use `configward --tool migrate preview .mcp.json .codex/config.toml review/config.toml` to prepare a separate portable Codex candidate from Claude JSON. The migration preserves unrelated TOML values and target-only servers, verifies the full resulting document and comparison, and requires a reviewed digest before publishing a new copy. No original is overwritten. Complex layouts and unsupported settings require manual review. See the [migration guide](docs/migration.md).

## Additional validation in 0.3.0

The 0.3.0 CLI rejects duplicate JSON object keys and nonstandard JSON constants in the Python CLI, detects competing MCP server mappings, and checks that provided transport values are nonempty strings. These are configuration-shape checks, not complete client-specific schemas.

The 0.4.0 source also checks duplicate JSON keys in the browser and extension, supports comments and trailing commas for editor-managed `.vscode/mcp.json`, and provides syntax line numbers in CLI JSON reports. Other JSON filenames remain strict. These improvements are not in the older 0.3.0 Python package or 0.1.0 VSIX. The converter continues to require strict JSON.

## Doctor: diagnostic guidance and repair plans

The 0.4.0 CLI includes `configward-doctor`, an offline explanation catalog and conservative repair planner. It explains each finding and can propose precise trailing-comma deletions for strict JSON after rechecking a candidate in memory. It never modifies files or outputs source values in repair plans. See the [Doctor guide](docs/doctor.md). This command is available in 0.4.0 and newer.

~~~sh
configward-doctor .mcp.json --json
configward-doctor --rule JSON_DUPLICATE_KEY
~~~

## Risk: static MCP security review

The 0.4.0 command `configward-risk` adds heuristic risk guidance for embedded authentication, shell execution, unpinned packages, remote HTTP, privileged containers and selected environment settings. It reports review coverage separately from risk findings and never executes a configured command or contacts an endpoint. See the [Risk guide and labeled test corpus](docs/risk.md). This is not a comprehensive security scanner and is available in 0.4.0 and newer.

~~~sh
configward-risk . --fail-on medium --json
~~~

## Skills: advanced metadata and resource review

The optional `configward-skills` command checks selected Agent Skills requirements using bounded YAML parsing, with separate review warnings for metadata extensions, tool scope, skill length, duplicate names and simple relative references. Install the optional extra from a reviewed source checkout with `python -m pip install ".[skills]"`. See the [Skills guide](docs/skills.md) for limitations. No scripts or linked content are executed or loaded.

~~~sh
configward-skills ./skills --strict --json
~~~

## Optimize: context inventory and redundancy review

The dependency-free command `configward-optimize` measures instruction-file sizes, provides an explicitly approximate token proxy, and locates exactly repeated plain-text paragraphs within and across supported files. Configurable byte budgets and incomplete-review reporting are available for CI. It never outputs instruction contents or edits files. See the [Optimize guide](docs/optimize.md).

~~~sh
configward-optimize . --file-budget 16000 --corpus-budget 64000 --json
~~~

### Measured token packing (0.5.0 alpha preview)

The optional `python -m configward_token_pack` module selects complete
reviewed memory records against a real local tokenizer budget. It
preserves mandatory records and original ordering, reports measured
baseline and packed payload counts, and never rewrites instructions.
Install `.[tokens]` separately and select a reviewed local tokenizer JSON.
The measured payload is not the complete provider prompt or billing
count. See the [Optimize guide](docs/optimize.md#measured-token-packing-development-preview).

## Memory: explicit local project notebook

The dependency-free command `configward-memory` records user-authored decisions, facts, tasks and notes in a separate SQLite store for each project, outside the repository. It supports add, list, literal search, show, replace, forget and bounded JSON context export. It never automatically ingests chats or project files, executes notes, or contacts a server. Read the [Memory guide](docs/memory.md) before storing any information: the database is not encrypted.

~~~sh
configward-memory list
configward-memory context --kind decision --budget 12000
~~~

### Semantic memory (0.5.0 alpha preview)

The optional `python -m configward_semantic` module ranks existing local
memory records by embedding similarity using an explicitly selected,
reviewed local Sentence Transformers model. Install `.[semantic]` separately;
no automatic model download or cloud embedding API is used by ConfigWard.
The core literal-memory CLI remains dependency-free. See the [Memory guide](docs/memory.md#optional-semantic-retrieval-development-preview).
Synthetic encoder tests validate the retrieval contracts; real model
quality and compatibility remain to be validated.

## Workflow: dependency-aware development plans

The dependency-free `configward-workflow` command validates structured tasks, acceptance criteria, dependency order and evidence phases. It supports test-first and standard profiles, next-step guidance, explicit recording and reopening a task with its dependents. It emits revised plans without modifying the input. Recorded completeness is not independently verified test success. See the [Workflow guide](docs/workflow.md).

~~~sh
configward-workflow init --title "Add a check" --accept "Add a regression test." > workflow.json
configward-workflow status workflow.json
~~~

## Agents: role-based coordination

The dependency-free `configward-agents` command matches ready Workflow phases to configurable agent-role labels, creates explicit task handoffs, and accepts batches of user-attested results against the current plan snapshot. It proposes assignments only; it does not launch agents, call models or grant permissions. See the [Agents guide](docs/agents.md).

~~~sh
configward-agents schedule workflow.json --max-parallel 4
configward-agents handoff workflow.json task-1
~~~

## Dashboard: unified local review

The `configward-dashboard` command creates a self-contained HTML or JSON report combining diagnostics, MCP risk review, context inventory, optional advanced skill validation, and an explicitly selected workflow plan. Version 0.5.0 adds expandable detail tables and optional redacted summaries of explicitly selected Runtime, Memory retrieval and token-pack result JSON files. It does not start a server, open the Memory database, execute agents, load models or upload data. See the [Dashboard guide](docs/dashboard.md).

~~~sh
configward-dashboard . > configward-report.html
configward-dashboard . --skills --workflow workflow.json --json
# 0.5.0: summarize explicitly generated results
configward-dashboard . --runtime-result runtime-result.json --memory-result memory-context.json --token-report token-report.json > dashboard.html
~~~

## Benchmark: reproducible rule-code evaluation

The `configward-benchmark` command evaluates ConfigWard against 52 bundled synthetic cases, measures coverage, precision, recall, F1 and local analyzer timing, and scores explicit normalized predictions from other tools without executing them. The corpus is project-authored regression data, not an independent security benchmark. See the [evaluation guide](docs/benchmark.md).

~~~sh
configward-benchmark run --repeat 3
configward-benchmark run --require-exact
~~~

### Paired agent comparison (0.5.0 alpha preview)

The dependency-free `python -m configward_agent_benchmark` module freezes a shared evaluation protocol and scores imported, paired trials for 2–4 tool configurations. It reports task pass rates, coverage, elapsed time, token use and actual recorded costs with explicit missing-data counts. It does not execute competing agents or establish independent superiority. See the [paired study protocol](docs/benchmark.md#paired-development-agent-comparison-source-preview).

The [hosted MCP maintenance pilot](https://github.com/rossell93/configward/tree/main/bench/pilot-01) compares a coding agent working with standard local tools against the same agent profile using ConfigWard. The report links the frozen tasks, all submissions and the results of automated grading.

## Quality Gate: revision-bound test evidence (0.5.0 alpha preview)

The dependency-free `python -m configward_quality_gate` command checks explicit JUnit reports against a separately controlled policy, requires consistent artifact digests and an expected revision, and optionally checks recorded workflow completion. It fails closed on missing or inconsistent evidence, test failures and insufficient coverage of the specified minimum test counts. It does not execute tests, authenticate evidence or merge changes. See the [Quality Gate guide](docs/quality-gate.md).

## Adaptive Agent Router (0.5.0 alpha preview)

The dependency-free `python -m configward_router` command recommends advisory providers for up to four explicitly selected workflow tasks. It filters caller-declared capability, risk and context constraints, maximizes the number of viable assignments, and optimizes the declared cost or latency under a shared budget. Recommendations never execute agents or replace Runtime approval. See the [Router guide](docs/router.md).

## Unified task intelligence (0.5.0 alpha preview)

The `configward --tool assist request.json` command selects the applicable local review or supervised preview from explicit structured goals: review, reconcile, repair, advisory or quality. Combined Doctor/Risk review shares one selected file snapshot, migration does not add redundant comparison calls, and blocked/unsupported goals never fall back to an agent. The original tools retain their approval boundaries. See the [unified task guide](docs/assist.md).

## Intelligent Orchestrator (0.5.0 alpha preview)

The `configward-orchestrate` / `configward --tool orchestrate` command connects explicit Workflow tasks, Router profiles, measured context and the existing sequential/parallel advisory Runtime. It blocks the entire proposal if any task cannot be routed, shows exact requests for review, and requires a fresh combined approval before delegating to Runtime. Optional prepared Context Intelligence reports can be revalidated using their local tokenizer. No automatic memory reads, implementation, test execution or workflow advancement. See the [orchestrator guide](docs/orchestrator.md).

## Context Intelligence (0.5.0 alpha preview)

The `python -m configward_context` module combines explicit project-memory retrieval, optional local embedding ranks, mandatory records and exact byte/token budgets for the complete advisory Runtime prompt. Review the generated report, then extract a task-bound context for a separate Runtime preview. No automatic external model invocation or source modification occurs. See the [Context Intelligence guide](docs/context.md).

## Supervised Self-Healing (0.5.0 alpha preview)

The dependency-free `python -m configward_heal` command previews trailing-comma repairs in strict JSON configurations, requires a finding-free candidate under the supported static checks, and exports only a separately approved new copy. Verification binds the current original and candidate to the reviewed digest. It never overwrites the original or executes configured commands. See the [Self-Healing guide](docs/self-healing.md).

## Continuous learning from verified repairs (0.5.0 alpha preview)

`python -m configward_learning` records a repair in local project history after verifying the approved copy against its source. When you review a new trailing-comma repair, the command shows how many distinct inputs of the same configuration kind have a verified example in that project. [Guide and worked example](docs/learning.md).

## VS Code extension (preview)

The [VS Code extension](vscode/README.md) provides local diagnostics for supported open instruction and MCP JSON files, with no Python installation or server execution. [Download VSIX 0.1.1](https://github.com/rossell93/configward/releases/download/v0.4.0/configward-vscode-0.1.1.vsix) from GitHub Releases, or build from a reviewed checkout using the extension installation guide. The extension version is independent of the Python package. This is experimental software; a clean diagnostic result is not a security guarantee.

## Design principles

- Local-first; analysis commands are read-only and never launch configured MCP servers. Explicit Memory write commands affect only the separate local memory store.
- Conservative checks; never prints matched credential values.
- Bounded reads, ignored common dependency directories and no symlink traversal.
- Simple implementation with reproducible tests.

## Limitations

This alpha is not a full security scanner, YAML parser or complete client-specific schema validator. Credential heuristics can miss secrets or flag synthetic examples. Files outside supported names are not scanned. Review all findings manually. Use only on trusted local directories.

## Feedback

Tried ConfigWard with a synthetic project? Share your experience in the [early-adopter feedback issue](https://github.com/rossell93/configward/issues/1). Report reproducible problems using the smallest possible sample and never share credentials or private configuration.

## Development and roadmap

Run `python -m unittest -v` to test the Python CLI and `node --test tests/checker.test.cjs tests/converter.test.cjs` to test the browser tools. See the [changelog](CHANGELOG.md) for release history. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) before opening issues or pull requests.

- Versioned per-client schemas and richer skill validation.
- Cross-client compatibility reports and safe migration suggestions.
- Additional synthetic fixtures and a more complete schema validator.

## License

MIT. A [RossellForge](https://github.com/rossell93) project.

### Competitive benchmark design

The [competitive study kit](bench/competitive-01/README.md) defines a four-arm comparison with the baseline, ConfigWard, Superpowers and ECC. It pins source revisions, balances the 64 trial cells and validates the frozen graders. No live comparative results are available yet. The earlier paired MCP pilot remains the only completed live agent comparison.
