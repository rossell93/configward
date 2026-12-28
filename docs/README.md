# ConfigWard documentation

[Project overview](../README.md) · [Interactive browser demo](https://rossell93.github.io/configward/) · [Changelog](../CHANGELOG.md)

Choose the component and task you need. The standalone skill is **1.0.0**,
the development CLI uses **0.5.1a7 alpha source**, and the skills-only plugin is **0.2.0**.
The [verified GitHub 0.5.1a7 pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a7) is a frozen alpha revision; this checkout may include later changes. The recorded PyPI 0.4.0 release is separate.
They have separate versions and installation paths. See the
[recorded CLI release status](installation.md#versions-and-recorded-release-status)
before applying development examples to an installed package.

To resume development of this repository, read [AGENTS.md](../AGENTS.md), the
[project handoff](../HANDOFF.md) and the [continuity guide](continuity.md).
They preserve selected project state, not automatic chat history; verify the
current revision and ownership before acting.

## Getting started

- [Install and use the skill](agent-integration.md): GitHub and project-local installation, invocation, integrity checks and migration from the legacy skill.
- [Install the optional CLI](installation.md): source, PyPI, local wheels and troubleshooting.
- [Package the plugin](plugin-distribution.md): preview, reproducible ZIP, local testing and separate directory submission.
- [Safe first run](../examples/README.md): synthetic MCP fragments and expected output.
- [Architecture and module ownership](architecture.md): Core/Workflow/Labs boundaries, module inventory and consolidation criteria.
- [Tool reference and scanner quick start](tools.md): all fifteen unified commands, advanced modules, supported files and exit codes.

## Configuration review and migration

| Guide | Use it for |
| --- | --- |
| [MCP compatibility](mcp-compatibility.md) | Discovery scope, supported client formats and limitations |
| [Doctor](doctor.md) | Finding explanations and conservative repair plans |
| [Risk](risk.md) | Static MCP risk indicators and review coverage |
| [Skills](skills.md) | Optional YAML metadata and resource checks |
| [Conversion](conversion.md) | Supported Claude Code JSON and Codex TOML fragments |
| [Comparison](compare.md) | Literal cross-client MCP drift, including supported VS Code JSONC |
| [Migration](migration.md) | Preview and approve a verified portable candidate as a new copy |
| [Copilot migration preflight](copilot-migration-preflight.md) | Review editor/native configuration boundaries without conversion or runtime approval |
| [Public plugin authentication preflight](public-plugin-preflight.md) | Local [fixed-remote review](https://rossell93.github.io/configward/#public-plugin-preflight); no submission or runtime approval |
| [Self-Healing](self-healing.md) | Review and export an approved trailing-comma repair |
| [Learning](learning.md) | Record verified repair examples in explicit project history |

## Context and project knowledge

- [Optimize](optimize.md): instruction sizes, repeated paragraphs and approximate token inventory.
- [Measured token packing](optimize.md#measured-token-packing-development-preview): complete records under a reviewed local tokenizer budget.
- [Memory](memory.md): an explicit local SQLite notebook and bounded context export.
- [Semantic retrieval](memory.md#optional-semantic-retrieval-development-preview): optional ranking with a separately selected local model.
- [Context Intelligence](context.md): task-bound memory retrieval and complete advisory-prompt budgets.

## Workflow and supervised agents

- [Workflow](workflow.md): structured tasks, dependencies, acceptance criteria and recorded evidence.
- [Agents](agents.md): proposed role assignments, handoffs and user-attested results.
- [Router](router.md): provider recommendations under caller-declared constraints and budgets.
- [Runtime](runtime.md): reviewed single, sequential and parallel advisory calls through separately installed external CLIs.
- [Orchestrator](orchestrator.md): routing, context preparation and combined Runtime approval.
- [Assist](assist.md): explicit review, reconciliation, repair, advisory and quality goals.

## Reports and evidence

- [Dashboard](dashboard.md): static HTML/JSON diagnostics and explicitly selected result summaries.
- [Quality Gate](quality-gate.md): revision-bound JUnit evidence and separately controlled policy.
- [Benchmark](benchmark.md): the 52-case synthetic rule corpus and scoring limits.
- [Paired agent evaluation](benchmark.md#paired-development-agent-comparison-source-preview): frozen protocols, imported observations and missing-data reporting.

## Integrations

- [Native MCP server](mcp-server.md): five read-only stdio review tools scoped to a selected trusted project; requires the optional MCP extra.
- [GitHub Actions](ci-integration.md): a pinned integration example.
- [VS Code extension](../vscode/README.md): open-file diagnostics, the documented VSIX 0.1.1 download and local builds. Its version is independent of the CLI.
- [Plugin distribution](plugin-distribution.md): the skills-only bundle does not include the CLI or the optional MCP server.
- [Privacy policy](privacy.html): plugin, website and public support practices.

## Browser demo

The [public checker](https://rossell93.github.io/configward/#playground),
[converter](https://rossell93.github.io/configward/#converter) and
[Copilot boundary review](https://rossell93.github.io/configward/#copilot-preflight)
run locally in the browser without sending the entered configuration to a
server. The Copilot panel is a manual review aid, not a converter or a
permission-equivalence check. Use synthetic
examples, never real credentials. Their supported rules and formats are narrower
than the Python tools; a clean result does not prove security or compatibility.

When JSONC mode is selected for an editor-managed `servers` configuration,
the browser checker and the source VS Code extension also check recognized
sandbox option types, using the same redacted diagnostic code as Scanner.
The extension applies this only to workspace `.vscode/mcp.json`. These
shape checks never inspect referenced paths or certify sandbox enforcement.

From a checkout, serve the existing site locally:

~~~sh
python -m http.server 8000 --directory docs
~~~

Open `http://localhost:8000`. The checker rejects duplicate keys and offers an
explicit editor-JSONC switch. The converter rejects unsupported TOML syntax and
incompatible fields rather than silently dropping settings. Its output is a
fragment, not a replacement for existing configuration. See the
[conversion guide](conversion.md#browser-preview) for the exact subset.

## Repository map

| Path | Responsibility |
| --- | --- |
| `configward*.py` | Python engine and public module entry points (kept in place for compatibility) |
| [`tests/`](../tests/) | Python regression suite, browser tests and synthetic JSON fixtures |
| [`skills/`](../skills/) | Standalone skills and their resources |
| [`scripts/`](../scripts/) | Installation, packaging and distribution verification |
| [`docs/`](./) | Technical guides and the GitHub Pages demo |
| [`bench/`](../bench/) | Reproducible experiments, frozen evaluation protocols and evidence |
| [`configward_benchmark_data/`](../configward_benchmark_data/) | Bundled synthetic rule corpus |
| [`examples/`](../examples/) | Safe sample configurations |
| [`vscode/`](../vscode/) | Editor extension |
| [`.github/workflows/`](../.github/workflows/) | CI and separately controlled publishing |
| [`pyproject.toml`](../pyproject.toml), [`MANIFEST.in`](../MANIFEST.in) | Python packaging contracts |
| [`plugin.json`](../plugin.json), [`action.yml`](../action.yml) | Portable plugin and reusable Action metadata |

## Project and evaluation

[Changelog](../CHANGELOG.md) · [Contributing and local checks](../CONTRIBUTING.md) ·
[Security policy](../SECURITY.md) · [Publishing guide](../PUBLISHING.md) ·
[MIT license](../LICENSE)

The documented [paired MCP maintenance pilot](../bench/pilot-01/README.md)
retains frozen tasks, submissions and automated grading. The
[competitive study kit](../bench/competitive-01/README.md) defines a four-arm
comparison of baseline Codex, ConfigWard, Superpowers and ECC, with pinned
revisions, balanced trial cells and frozen graders. The repository's documented
status distinguishes the completed paired pilot from the competitive design;
it does not report live competitive results or establish general superiority.

The roadmap includes versioned per-client schemas, richer skill validation,
broader cross-client compatibility and migration guidance, and additional
synthetic fixtures. Existing implementations and their present limits are
documented in the guides above; roadmap items are not delivered capabilities.

Share reproducible feedback in the [early-adopter issue](https://github.com/rossell93/configward/issues/1)
using the smallest synthetic sample. Do not include private configuration or
credentials. Follow the security policy for vulnerability reports.
