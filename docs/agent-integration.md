# First-party ConfigWard development skill

The bundled [configward-development](../skills/configward-development/SKILL.md)
skill teaches a compatible coding agent when to use the prepared ConfigWard
0.5.0 commands. It uses the open Agent Skills format and includes a focused
command reference and the MIT license. It is an initial instruction-based
integration, not an autonomous agent runtime, official provider plugin or
proof of improved model performance.

Skill version 0.2.1 bundles complete `assist` requests for configuration review
and comparison, including absolute-path requirements and exit meanings. These
two routes do not require access to this source checkout's documentation.

## Install

Review the complete skill folder and installer first. Install the CLI
separately in an appropriate Python environment from a reviewed 0.5.0 source checkout. The previous PyPI version is 0.4.0 until publication succeeds:

~~~sh
python -m pip install ".[skills]"
configward --version
~~~

From a reviewed checkout of this repository, select an existing trusted
project. Preview (no changes), then explicitly apply for the desired client:

~~~sh
python scripts/install_skill.py --project /path/to/project --client codex
python scripts/install_skill.py --project /path/to/project --client codex --apply
~~~

Use `--client claude` for Claude Code. The installer targets exactly:

| Client | Project path |
| --- | --- |
| Codex | .agents/skills/configward-development/ |
| Claude Code | .claude/skills/configward-development/ |

These paths follow the clients' documented local skill discovery. The
installer and skill resources are provided by the source checkout or source
archive, not the wheel. It copies only the three known resources, never installs
packages, sets up hooks, modifies agent permissions, writes global skills,
or overwrites an existing skill. Preview includes resource hashes.
Alternatively copy the complete skill directory manually to the desired path.

Start a local agent session in the project. Ask it to use
`configward-development` to review the current MCP configuration.
Claude Code also supports explicit slash invocation
`/configward-development`. Codex offers skill selection; if discovery
does not refresh, restart the session. Managed policies, client versions
and host permissions can affect discovery.

## Check and maintain

~~~sh
configward --tool skills .agents/skills/configward-development --strict --json
~~~

Use the corresponding path for Claude Code. Installing copies for both
clients in one project can intentionally trigger duplicate-name review
warnings when scanning the whole project. Do not delete one blindly.
The installer refuses updates to an existing folder; review new source
and back up or manually replace your own copy if appropriate.

Use trusted local workspaces only. The installer refuses linked destination
components, and handles ordinary write failures without recursively deleting
directories. It is not a sandbox against concurrent filesystem tampering.
An interrupted install may require manual cleanup.

No actual Codex or Claude Code session is launched by the installer or CI.
The tests validate metadata, paths, exact file copies, refusal of overwrites,
and preview behavior. Manual discovery and agent-behavior evaluation remain
necessary. Review agent prompts and outputs before sharing private data.

References: [Agent Skills specification](https://agentskills.io/specification),
[Codex skills](https://developers.openai.com/codex/skills),
[Claude Code skills](https://code.claude.com/docs/en/skills).
