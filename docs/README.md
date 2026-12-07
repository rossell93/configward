# ConfigWard documentation

[Project overview](../README.md) · [Interactive browser demo](https://rossell93.github.io/configward/) · [Changelog](../CHANGELOG.md)

Use the standalone development skill on its own, or add the optional local-first
Python CLI for configuration checks and supervised workflows. The CLI in this
checkout is an experimental 0.5.0 development version; the skill and plugin
have separate versions. Start with a synthetic project and reviewed inputs.

## Start here

| Guide | Purpose |
| --- | --- |
| [Agent integration](agent-integration.md) | Install the standalone skill and verify the project copy |
| [CLI installation](installation.md) | Install and verify the optional Python engine |
| [Command reference](tools.md) | Select the appropriate tool and optional dependencies |
| [Plugin distribution](plugin-distribution.md) | Build and inspect the reproducible skills-only ZIP |
| [Examples](../examples/README.md) | Try known synthetic inputs |
| [CI integration](ci-integration.md) | Run the reusable GitHub Action |

## Capabilities

| Area | Guides |
| --- | --- |
| Configuration and risk | [Doctor](doctor.md), [Risk](risk.md), [Skills](skills.md), [MCP compatibility](mcp-compatibility.md) |
| Cross-client portability | [Convert](conversion.md), [Compare](compare.md), [Migrate](migration.md), [MCP server](mcp-server.md) |
| Context and memory | [Optimize](optimize.md), [Memory](memory.md), [Context Intelligence](context.md) |
| Planning and advisory execution | [Workflow](workflow.md), [Agents](agents.md), [Router](router.md), [Runtime](runtime.md), [Orchestrator](orchestrator.md), [Assist](assist.md) |
| Evidence and reporting | [Dashboard](dashboard.md), [Quality Gate](quality-gate.md), [Benchmark](benchmark.md) |
| Supervised repair | [Self-healing](self-healing.md), [Learning](learning.md) |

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

## Development and trust boundaries

See [Contributing](../CONTRIBUTING.md) for the test commands and
[Security](../SECURITY.md) for reporting vulnerabilities. Follow the separate
[publishing guide](../PUBLISHING.md) for releases. A successful local check,
package build or synthetic benchmark does not establish native skill discovery,
security guarantees, publication approval or superiority over other agents.
Never paste real credentials into the browser demo or public issues.
