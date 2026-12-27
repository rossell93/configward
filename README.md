# ConfigWard

<div align="center">

<img src="docs/configward-header.svg" alt="ConfigWard — Build smarter. Configure safer. Local-first tooling for AI agents and MCP." width="100%">

[**Try the playground**](https://rossell93.github.io/configward/#playground) · [**Install**](#install-the-optional-cli) · [**Documentation**](docs/README.md) · [**Releases**](https://github.com/rossell93/configward/releases) · [**Report an issue**](https://github.com/rossell93/configward/issues)

</div>

[![PyPI](https://img.shields.io/pypi/v/rossellforge-configward)](https://pypi.org/project/rossellforge-configward/) [![Tests](https://github.com/rossell93/configward/actions/workflows/tests.yml/badge.svg)](https://github.com/rossell93/configward/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) [![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

**ConfigWard is a local-first toolkit for reviewing AI coding-agent
configuration and MCP settings.** Start by checking supported files for
syntax, shape and selected risk indicators. Optional tools can compare
client configurations or prepare separately approved, verified copies.

The core checks do **not** launch configured MCP servers or contact their
endpoints. A clean report does not prove security or full client compatibility.

## Start here

| If you want to… | Start with |
| --- | --- |
| Try a check in your browser | [Interactive playground](https://rossell93.github.io/configward/#playground) with synthetic data; no installation. |
| Review a Copilot MCP migration before changing clients | [Browser boundary review](https://rossell93.github.io/configward/#copilot-preflight) and [manual preflight guide](docs/copilot-migration-preflight.md); no conversion or runtime approval. |
| Review public fixed-remote plugin authentication settings | [Local preflight](https://rossell93.github.io/configward/#public-plugin-preflight) and [scope guide](docs/public-plugin-preflight.md); no endpoint connection or submission approval. |
| Install the published CLI | [PyPI release history](https://pypi.org/project/rossellforge-configward/#history); choose a listed version in a dedicated environment. |
| Try a verified GitHub pre-release | [GitHub pre-releases](https://github.com/rossell93/configward/releases) and the [verified installation guide](https://github.com/rossell93/configward/blob/main/docs/installation.md#versions-and-recorded-release-status), or use a reviewed source checkout. |
| Add project-local guidance to a coding agent | [Standalone Skill](docs/agent-integration.md), separate from the CLI. |

## Live demonstration: find, review, recheck

[![Observed synthetic MCP findings before and after a manual correction](docs/configward-demo.svg)](docs/visual-demo.md)

[Reproduce the checker and converter demonstration](docs/visual-demo.md) or
[try it live in your browser](https://rossell93.github.io/configward/#playground).
The illustrated result uses synthetic data and limited checks; it is not an
automatic repair or security certification.

## Try a configuration check without installing anything

From a reviewed source checkout with Python 3.11 or newer, run:

```sh
python configward.py examples/portable --strict --require-coverage
python configward.py --tools
```

The first command should report `2 file(s) checked; 0 finding(s).` and
`Coverage complete: 2/2 attempted file(s) read.` If you accidentally scan a
directory with no supported files, coverage is incomplete and the exit code
is 2; a zero-file scan is not evidence that the project was checked.
These are synthetic placeholders; ConfigWard does not launch the sample MCP
servers. On Windows, `py -3.12` can replace `python` if necessary.

To explain findings and check the same read coverage in one pass on this
reviewed **development checkout**, use Doctor:

```sh
python configward.py --tool doctor examples/portable --strict --require-coverage
```

This is read-only. Opt-in Doctor coverage was introduced in the GitHub
0.5.1a4 pre-release; the earlier 0.5.1a3 wheel requires separate Doctor and
scanner runs if both explanations and coverage are required. See the
[installed first-run comparison](bench/core-ux-01/README.md#installed-first-run-doctor-coverage).

Use `python configward.py /path/to/project --json` only for a trusted local
project. Unsupported filenames are ignored; see the
[supported file matrix](docs/tools.md#supported-files-and-checks).

## Install the optional CLI

**Try a verified GitHub pre-release:** choose a listed release in
[GitHub Releases](https://github.com/rossell93/configward/releases) and follow the
[current verified installation guide](https://github.com/rossell93/configward/blob/main/docs/installation.md#versions-and-recorded-release-status)
for that exact tag and wheel digest.
No source checkout or package index is required for the Core CLI.

For PyPI, check the [release history](https://pypi.org/project/rossellforge-configward/#history)
and install an explicitly listed version into a dedicated environment. The
recorded 0.4.0 PyPI release does not provide the newer commands. A GitHub
pre-release is not a PyPI publication, and current main may contain unreleased
changes. See [version-specific installation instructions](https://github.com/rossell93/configward/blob/main/docs/installation.md#install-a-published-package).

To use the installed entry points from a reviewed source checkout, create a separate environment:

```sh
python scripts/install.py
```

The installer prints the **actual launcher path**; it does not put
`configward` on your global `PATH`. Run the resulting executable directly:

| Platform | First scan after installation |
| --- | --- |
| macOS / Linux | `./.venv/bin/configward examples/portable --strict --require-coverage` |
| Windows PowerShell | `& .\.venv\Scripts\configward.exe examples/portable --strict --require-coverage` |

Choose a fresh destination with `--dest` if `.venv` already exists.
See [full installation instructions](https://github.com/rossell93/configward/blob/main/docs/installation.md) and
[portable conversion examples](examples/README.md).

## Choose the component you need

| Component | Source version | Intended use |
| --- | --- | --- |
| [Core CLI](docs/tools.md) | 0.5.1a6 **alpha source** ([GitHub release history](https://github.com/rossell93/configward/releases); check exact revision) | Local configuration diagnosis, comparison and reviewed migration |
| [Standalone Skill](docs/agent-integration.md) | 1.0.0 | A host-aware workflow for planning, tool selection and checking deliverables |
| [Portable skill plugin](docs/plugin-distribution.md) | 0.2.0 | Distributable skill bundle, separate from the Python engine |
| [Integrations](docs/README.md#integrations) | Independent | Optional VS Code, GitHub Actions and MCP routes |

**These versions are independent.** The version prepared in this repository
may differ from the installed PyPI package. Review the
[recorded release status](https://github.com/rossell93/configward/blob/main/docs/installation.md#versions-and-recorded-release-status)
and check `configward --version` before assuming a command is installed.
The private plugin is not a public directory listing.

The CLI groups its fifteen existing tools into **Core**, **Workflow** and
**Labs** for discovery; it does not install or activate anything automatically.
[Architecture, module ownership and maturity boundaries](docs/architecture.md)
explain why the optional tools exist. The advanced Runtime and remote MCP
pilots require separate approval and are **not** a general remote project
analyzer or an autonomous agent.

## Install the standalone Skill instead

The Skill is an **instruction workflow**, not a new model or automatic
permission to access private data. For a client supporting GitHub skill
installation, select a trusted project and use the reviewed
`skills/configward` folder from this repository. For a local Codex project:

```sh
python scripts/install_skill.py --project /path/to/project --client codex
python scripts/install_skill.py --project /path/to/project --client codex --apply
```

Use `--client claude` for Claude Code. The first command previews; the second
applies a project-local install after review. See
[installation, integrity and rollback](docs/agent-integration.md).
The Skill does not require the Python CLI.

## Try the browser demo

The [local browser checker](https://rossell93.github.io/configward/#playground)
and [MCP converter](https://rossell93.github.io/configward/#converter)
cover a smaller supported subset. The [Copilot migration preflight](https://rossell93.github.io/configward/#copilot-preflight)
flags editor/native boundaries for manual review; it does not convert or
prove compatibility. These browser tools process entered data locally. Start
with synthetic examples; do not enter credentials.
See the [browser demo limitations](docs/README.md#browser-demo).

## Scope, evidence and feedback

ConfigWard is **early alpha**. Client-specific compatibility, permission
handling and optional model workflows need independent acceptance evidence;
passing synthetic tests does not establish real-world model superiority,
cost savings or production readiness. See [security boundaries](SECURITY.md),
[full documentation](docs/README.md) and [evaluation evidence](docs/README.md#project-and-evaluation).

Please report a reproducible issue using **synthetic, redacted** inputs:
[early-adopter feedback](https://github.com/rossell93/configward/issues/1).
Do not include credentials, customer files or private transcripts.

## Development

[Contributing and local checks](CONTRIBUTING.md) ·
[Architecture and consolidation criteria](docs/architecture.md) ·
[Changelog](CHANGELOG.md) · [Project handoff](HANDOFF.md) ·
[Continuity procedure](docs/continuity.md)

License: [MIT](LICENSE). Maintained as a [RossellForge](https://github.com/rossell93) project.
