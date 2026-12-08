# ConfigWard

![ConfigWard emblem](docs/logo.svg)

**Build smarter. Configure safer.**

[![PyPI](https://img.shields.io/pypi/v/rossellforge-configward)](https://pypi.org/project/rossellforge-configward/) [![Tests](https://github.com/rossell93/configward/actions/workflows/tests.yml/badge.svg)](https://github.com/rossell93/configward/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) [![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

ConfigWard provides a standalone cross-domain skill and an optional CLI for
reviewing agent instructions, skills and MCP configuration. Universal Workflow
adapts the effort, tool choice and acceptance checks to software, documents,
design, media, data and business deliverables using the host's available tools.

| Component | Version | What it provides |
| --- | --- | --- |
| [Skill](docs/agent-integration.md) | 0.6.0 | Universal Workflow, Intelligent Tool Selection and optional evidence, recovery and context routes |
| [CLI](docs/installation.md) | 0.5.0 alpha checkout | Local diagnostics, structured plans and optional supervised tools |
| [Plugin](docs/plugin-distribution.md) | 0.1.5 | A portable skills-only package containing the 0.6.0 skill |

These versions are independent. The [installation guide](docs/installation.md#versions-and-recorded-release-status)
distinguishes the prepared CLI from the recorded PyPI release. Building or
installing the plugin does not establish a public ChatGPT directory listing.

Resuming development of this repository in another chat? Read the
[project handoff](HANDOFF.md) and [continuity guide](docs/continuity.md).
They preserve selected project state; they do not automatically share chat history.

## Install the ConfigWard skill

With a client that supports GitHub skill installation, select your project and ask:

> Instala el skill ConfigWard desde https://github.com/rossell93/configward, carpeta skills/configward

Use a reviewed revision and install the complete skill folder. Alternatively,
from a reviewed checkout with Python 3.11 or newer, preview and install into an
existing trusted project:

~~~sh
python scripts/install_skill.py --project /path/to/project --client codex
python scripts/install_skill.py --project /path/to/project --client codex --apply
~~~

Invoke `$configward` in Codex or `/configward` in Claude Code; use `--client claude`
for the latter's installation. The installer copies five bundled resources and
refuses an existing canonical or legacy skill. [Installation, integrity checks,
discovery and migration](docs/agent-integration.md) · [Plugin packaging](docs/plugin-distribution.md)

## Install the ConfigWard CLI

The CLI is optional. From a reviewed checkout with Python 3.11 or newer:

~~~sh
python scripts/install.py
~~~

The installer creates a fresh `.venv` and prints the verified executable path.
See the [installation guide](docs/installation.md) for Windows, macOS, Linux,
PyPI and local-wheel options. Once installed, try the [synthetic examples](examples/README.md)
and the [scanner quick start](docs/tools.md#scanner-quick-start).

## Documentation

Start with the [documentation index](docs/README.md) or choose a task:

| Task | Guides |
| --- | --- |
| Review instructions, skills or MCP settings | [Tool reference](docs/tools.md), [Doctor](docs/doctor.md), [Risk](docs/risk.md), [Skills](docs/skills.md) |
| Compare, convert or repair configurations | [Comparison](docs/compare.md), [conversion](docs/conversion.md), [migration](docs/migration.md), [verified repair](docs/self-healing.md) |
| Manage context and project knowledge | [Optimize](docs/optimize.md), [Memory](docs/memory.md), [Context](docs/context.md) |
| Plan work and supervise agent calls | [Workflow](docs/workflow.md), [Agents](docs/agents.md), [Runtime](docs/runtime.md), [Orchestrator](docs/orchestrator.md), [Assist](docs/assist.md) |
| Inspect reports and evidence | [Dashboard](docs/dashboard.md), [Quality Gate](docs/quality-gate.md), [Benchmark](docs/benchmark.md) |
| Integrate with other tools | [MCP server](docs/mcp-server.md), [GitHub Actions](docs/ci-integration.md), [VS Code](vscode/README.md) |

## Interactive demo

Try the [browser checker](https://rossell93.github.io/configward/#playground) and
[MCP converter](https://rossell93.github.io/configward/#converter) with synthetic
examples. They process input locally in the browser and cover a narrower scope
than the CLI. [Run the demo locally and review its limits](docs/README.md#browser-demo).

## Scope and evidence

Core analysis commands do not execute configured MCP servers or contact their
endpoints. Optional runtime adapters require separately reviewed agent calls.
Use trusted local projects and synthetic examples; never share credentials.
A clean report is not a security or compatibility guarantee, and recorded
workflow completion is not independently verified test success. See the
[tool boundaries](docs/tools.md#what-this-release-does-not-do) and [security policy](SECURITY.md).

## Development and roadmap

[Contributing and local checks](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) ·
[Roadmap and evaluation evidence](docs/README.md#project-and-evaluation) ·
[Early-adopter feedback](https://github.com/rossell93/configward/issues/1)

## License

MIT. A [RossellForge](https://github.com/rossell93) project.
