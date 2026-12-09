# Install and use the ConfigWard skill

The bundled [`configward`](../skills/configward/SKILL.md) skill, version
**1.0.0**, provides Universal Workflow, Intelligent Tool Selection,
Artifact Quality Control, Learning & Recovery and Adaptive Intelligence for
a compatible assistant:
understand the task, scale effort to complexity and consequences, choose
suitable tools, produce scoped deliverables and check observed results.
It supports software, documents, design, media, data and business work.
It requires neither Superpowers nor the ConfigWard CLI. The agent uses its
existing tools under the user's scope and the host's permissions. Selection
checks output fit, available capabilities, authorization and side effects;
it does not install or activate tools, change permissions or guarantee
that an assistant follows the selected route. Artifact Quality Control adds
format-specific final-file checks, measured and visual evidence, and a
fail/not-checked distinction; it uses host tools, not an embedded renderer
or artifact validator. Learning & Recovery adds current-state reconciliation,
selective resumption and evidence-scoped lessons; it does not automatically
retry external actions, persist conversation data or train the model. Adaptive
Intelligence adds evidence-triggered mode changes, selective verification,
optional-reference loading and explicit stop conditions; it does not change
model reasoning settings or guarantee lower token use.

The optional ConfigWard 0.5.0 CLI adds configuration checks and structured
reports. Skill and CLI versions are separate. Installing the skill does not
install the CLI, start an agent, grant permissions or establish improved model
performance. The 1.0.0 skill retains the optional local skill recommendation,
quality-gate diagnosis, task-bound context and sequential/parallel recovery
routes and documents the existing explicitly verified trailing-comma repair
learning route. Check the actual command help in the reviewed interpreter; older
0.5.0 source revisions can lack these commands.

## Release acceptance

The 1.0.0 promotion changes the skill version and plugin presentation only;
workflow instructions and all four supporting skill resources remain exactly
those reviewed in 1.0.0-rc.1. The portable plugin version is independent (0.2.0).
The [RC1 PR](https://github.com/rossell93/configward/pull/93) and its
[post-merge CI](https://github.com/rossell93/configward/actions/runs/48092351937)
completed all 15 jobs successfully in each run, and the private RC1 skill was
discovered and read in ChatGPT. Its package matched the reviewed source.

The representative acceptance pilot covered the eleven workflow cases in the
[workflow guide](../skills/configward/references/development.md#representative-acceptance-scenarios)
with eight synthetic local functional exercises and three local boundary
simulations. The last two exercises tested an unauthorized mode change on a
disposable Linux file (denied, original unchanged) and a synthetic order with
an unknown delivery date (subtotal completed, confirmation left unsent).
This is supervised, same-session evidence, not an independent agent trial.
No external account permission change, independent missing-input interaction,
comparative agent-quality result or token-saving measurement is established.

Before finalizing the promotion, verify exact source/package integrity,
regression checks, PR and post-merge CI, local install/upgrade/rollback and
native discovery of the promoted skill. The 1.0 label describes the standalone
workflow, not the optional alpha engine, public plugin-directory approval,
nor a guarantee of model behavior. Keep the untested conditions visible.

## Install from GitHub

For an agent with a GitHub skill installer, select the intended project and
ask:

> Instala el skill ConfigWard desde https://github.com/rossell93/configward, carpeta skills/configward

Use a reviewed revision containing `skills/configward`. Have the installer
retain the complete directory, including its relative resources. The hosting
agent's installation flow determines the destination and any required
approval; the request alone does not prove installation or discovery.

The bundle contains five files:

- `SKILL.md`: entry point and skill metadata.
- `references/development.md`: Universal Workflow and development guidance without CLI dependencies.
- `references/commands.md`: optional CLI commands and their limits.
- `agents/openai.yaml`: Codex interface metadata.
- `LICENSE.txt`: MIT license.

For a reproducible installation, record the reviewed repository commit and
the installed destination. Do not copy only `SKILL.md`.

## Install from a local checkout

Review the skill folder and installer. With Python 3.11 or newer, run the
following from a reviewed checkout, selecting an existing trusted project.
The first command previews without writing; the second installs:

~~~sh
python scripts/install_skill.py --project /path/to/project --client codex
python scripts/install_skill.py --project /path/to/project --client codex --apply
~~~

Use `--client claude` for Claude Code. Quote paths containing spaces using
your shell's syntax. The installer targets exactly:

| Client | Project path | Explicit invocation |
| --- | --- | --- |
| Codex | `.agents/skills/configward/` | `$configward` |
| Claude Code | `.claude/skills/configward/` | `/configward` |

The installer and resources ship in the source checkout and source archive,
not the Python wheel. It copies only the five known resources. It does not
install packages, configure hooks, change permissions or write global skills.
Preview includes the installed files' hashes. Alternatively, copy the complete
skill directory manually to the selected client path.

Start a session in the project and invoke the skill, for example:

~~~text
$configward Review this change, identify the acceptance criteria and run the relevant checks.
~~~

Use `/configward` for Claude Code. Confirm that the client discovers the skill
from the expected path. If discovery does not refresh, restart the session.
Client versions, managed policies and host permissions can affect discovery.

## Optional MCP specialist — source-only pilot

The repository also includes \`skills/reviewing-mcp-configurations/SKILL.md\`
as a **narrow, experimental** specialist for selected Claude/Codex MCP JSON
and TOML drift review. It does not duplicate the general \`configward\`
workflow, install the Python CLI, contact providers or authorize transferring
private data to the remote synthetic pilots. Its first contract tests check
bounded metadata, safety wording and the existing local lexical recommender.
**Those tests do not establish native ChatGPT discovery, agent compliance,
quality gains or superiority over Superpowers.**

The current project-local skill installer and plugin ZIP builder deliberately
package **only** the original \`configward\` Skill. This prototype is **not**
installed or automatically discovered by that existing distribution.
Do not update the private ChatGPT plugin, publish this specialist or expand
the one-skill packaging contract until the new specialty has independent
scenario evaluations and a separately reviewed installation plan. The
existing Skill 1.0.0 and remote MCP scopes remain unchanged.

## Other installation and discovery surfaces

The external [Skills CLI](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)
can list and install a named skill from a GitHub repository. Once the reviewed
revision containing this bundle is available on GitHub, these are the relevant
commands:

~~~sh
npx skills add rossell93/configward --list
npx skills add rossell93/configward --skill configward --agent codex
npx skills add rossell93/configward --skill configward --agent claude-code
~~~

Choose the command for your client. This is a separate third-party installer;
review its package, destination and prompts. The preview and refusal guarantees
of `scripts/install_skill.py` do not apply to it. GitHub availability does not
guarantee listing or ranking on [skills.sh](https://www.skills.sh/docs/faq), or
discovery in another client's catalog.

Eligible ChatGPT accounts can install and manage skills through
[Plugins → Skills](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)
and the [plugin directory](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt).
Availability depends on the plan, workspace and permissions. ChatGPT does not
automatically discover this local Codex or Claude Code installation. Use the
installation or upload flow available in that account; providing instructions
in a chat alone does not establish a persistent installation.

### Verify what is actually active in a new ChatGPT conversation

Different components have **different evidence requirements**. A saved
private plugin release, a GitHub source update, a host's available Skills,
a discovered MCP tool and personalized instructions are not one installation
or one activation event. A private plugin release can also have a different
version from this repository's reproducible source package.

| Claim | Appropriate observation | What it does not prove |
| --- | --- | --- |
| A plugin is saved | Check the account's installed/owned plugin details and release version | Its Skill was selected or invoked in this conversation |
| A ConfigWard Skill is available | Find the actual `configward` skill in this host's current Skills list, then read its instructions | A local engine or remote tool is enabled |
| A ConfigWard Skill was used | Observe its instructions being loaded for the current relevant task | The Skill runs automatically in unrelated conversations |
| A ConfigWard MCP tool works | Discover the exact tool and run a **repository-authored synthetic** sample; inspect its result and scope notice | Access to private files, commands or general-purpose remote analysis |
| Python engine is installed | Inspect the actual selected CLI `--version` and `--tools` in the current environment | A development revision, full extras or native ChatGPT tool access |
| Personalized instructions are set | Confirm the saved text in the host's settings | Skills or plugins are installed and selected automatically |

For a fresh chat, ask the assistant to **check, not assume**: whether the
current host exposes the Skill, any relevant ConfigWard MCP tools, their
synthetic-only restrictions and project GitHub access. If the Skill is not
exposed but project instructions and GitHub are accessible, continue with
[AGENTS.md](../AGENTS.md), the [dated handoff](../HANDOFF.md) and supported
host tools; do not claim native Skill invocation. Do not send project files,
credentials or private transcripts to a synthetic-only remote pilot.

Global chat instructions may make the requested **methodology** more
consistent across conversations; they cannot force a Skill to load or grant
tool permissions. Skill availability and invocation remain host-dependent.
This checklist is an **observational procedure**, not a persistent startup
daemon or guarantee of automatic activation.

Publishing ConfigWard in the OpenAI plugin directory is a separate step with
[packaging, validation and review requirements](https://developers.openai.com/plugins/deploy/submission).
The [plugin distribution guide](plugin-distribution.md) describes the portable
manifest and reproducible ZIP build provided by this repository.
This repository's skill bundle does not establish that such a public listing
exists. Installation, discovery and the ability to execute the optional CLI
are separate checks on every platform.

## Migrate from configward-development

Existing `configward-development` copies keep their original name and
behavior. They are not updated automatically, and the new name is not an alias
for them. The installer refuses both preview and installation when either
`configward` or `configward-development` already exists in the selected
client's project skills directory.

To migrate, review and back up your existing copy, including local changes.
Move the old skill outside all directories discovered by the client, then
preview and install the new bundle. Renaming a backup inside the same skills
directory can leave it discoverable; do not keep both versions there. Review
other installation scopes through the client's own skill controls if an old
copy still appears. The project installer does not inspect or alter global
installations.

Installing one copy for each client in the same project is supported. A
whole-project skill scan can report duplicate names for these intentional
client-specific copies; review their paths before removing anything.

## Optional CLI checks

Use the development workflow directly when the CLI is unavailable. When
configuration analysis is useful, install the engine separately from a
reviewed 0.5.0 checkout into an appropriate Python environment:

~~~sh
python -m pip install ".[skills]"
configward --version
configward --tools
configward --tool skills .agents/skills/configward --strict --json
~~~

The `skills` extra is required for advanced skill validation. Use the Claude
path for its installed copy. The published 0.4.0 package does not provide all
commands in the 0.5.0 reference; check the actual version and tool listing
before use. The skill's `assist` review and comparison examples include their
complete request shapes, absolute-path rules and result semantics.

CLI reports retain their individual limits: Risk uses static heuristics,
Optimize estimates context size, Memory stores explicit records, Agents
proposes assignments, and Workflow records supplied evidence. They do not
establish security, token savings or independent test success.

## Verification and maintenance

### Read-only installation integrity check

Compare the selected client's installed project skill against the five known
resources in a reviewed checkout, without installing or repairing anything:

~~~sh
python scripts/install_skill.py --project /path/to/project --client codex --check
~~~

Use `--client claude` for Claude Code. `--check` and `--apply` are mutually
exclusive. The JSON report lists the expected and actual SHA-256 hashes of
valid resources, per-file status (`exact`, `line-endings-only`, `missing`,
`changed` or `invalid`), whether a legacy skill path exists, and unexpected
relative entries in the target directory or its two expected subdirectories.
Unexpected directories are reported by name, never traversed. File contents
are not printed; extra path names may still be sensitive.

| Exit | Meaning |
| --- | --- |
| 0 | All five resources match byte-for-byte, or differ only by CRLF/LF, with no legacy path or extras |
| 1 | Missing or changed resources, a legacy path, or unexpected entries |
| 2 | Incomplete comparison or invalid input (including unsafe directory paths, invalid resources, excessive entries or inaccessible paths) |

The report distinguishes `exact` from `line-endings-only` even though both
return 0. Check the report before treating the hashes as identical. Missing
resources are not created, legacy paths are not read or removed, and no
extra entries are opened. Files are limited to 64,000 bytes; each inventoried
directory is limited to 128 entries. Linked required files or directories are
refused. Use a trusted workspace that is not being modified concurrently.

An inaccessible or unsafe directory can produce an error on stderr instead of
a JSON report. This comparison checks only the selected project's copy, not
global skills, plugin installation, the client's native discovery, or whether
an agent follows the skill. Verify those separately.

### Preview a version-aware skill update (no writes)

A new source revision is not automatically installed in Codex, Claude Code,
or ChatGPT. The project installer intentionally refuses to overwrite an
existing `configward` skill. Before deciding whether an installed project
copy can be upgraded safely, compare it with **both** the previously reviewed
bundle and the new reviewed candidate:

~~~sh
python -I -B scripts/plan_skill_update.py \
  --project /path/to/project --client codex \
  --previous-source /path/to/old-checkout/skills/configward \
  --next-source /path/to/new-checkout/skills/configward
~~~

Both source arguments name the **skill directories**, not their repository
roots. This preview reads only the five declared source resources and the
selected client's local skill. It displays the old and new SHA-256 fingerprints
and per-file hashes, without echoing file contents. A `ready-for-review`
result means that the installed resources **exactly match** the previous
reviewed bundle and the next bundle has different bytes. `unchanged` means
both reviewed bundles have identical declared files. `blocked` means the
installed copy is not an exact match: missing, linked, altered, CRLF-only,
legacy or unexpected entries prevent treating the installation as untouched.
A malformed or inaccessible source is an error.

| Exit | Result | Meaning |
| --- | --- | --- |
| 0 | `ready-for-review` or `unchanged` | Read-only preview completed |
| 1 | `blocked` | Preserve the installed copy and investigate drift |
| 2 | Error | Inputs cannot be compared safely |

This command **never** writes, swaps, backs up or deletes a skill and does
not install an update. Do not interpret a preview as authorization to replace
files. Preserve the old copy and any local customizations, decide separately
how to stage a new copy, and verify native client discovery afterwards.
A tested update/apply and rollback mechanism remains a separate next task.
This preview cannot check host-global installations or update a ChatGPT
plugin or skill. Use trusted, stable source trees and directory ancestors;
it is not a filesystem sandbox or package authenticity check.

### Apply a reviewed skill update with a retained rollback copy

For **project-local Codex or Claude Code skills only**, the standalone
`scripts/update_skill.py` implements a separate, opt-in transaction. Do not
run it on the ChatGPT plugin store, a global skills directory, or an active
project with concurrent file writers. The current installed skill must be an
**exact** match to the previous reviewed bundle (not merely CRLF equivalent).
A second reviewed bundle must contain an actual change. Preview and rollback
preview are read-only.

From a reviewed ConfigWard source checkout, use two **independent,
trusted, stable source directories** of the complete skill bundle:

~~~sh
python -I -B scripts/update_skill.py preview --project /path/to/project --client codex --backup-name change-001 --previous-source /path/to/old/skills/configward --next-source /path/to/new/skills/configward
python -I -B scripts/update_skill.py apply --project /path/to/project --client codex --backup-name change-001 --previous-source /path/to/old/skills/configward --next-source /path/to/new/skills/configward --approve DIGEST_FROM_PREVIEW
~~~

Replace `DIGEST_FROM_PREVIEW` with the **current** output's
`approval_sha256`. This digest ties the operation to the selected client,
project, backup name and old/new file fingerprints. It is not a signature or
authorization to use untrusted sources. The backup name must use letters,
numbers, underscores or hyphens, beginning with a letter/number, and may be
up to 64 characters. Select a fresh, unique name for every update. The
transaction creates `.configward-skill-backups/<name>/` at the selected
project root, **outside** either client's discoverable skills directory.
The backup is private working state: do not commit, publish or casually
remove it.

The tool stages the reviewed new copy before activating it, writes a local
transaction record, moves the existing skill to `previous/`, and
moves the staged skill into the original path. It checks the resulting files
against the reviewed candidate. It does not execute an agent, add
dependencies, change permissions, contact network services or modify
another project skill. A successful response reports `state: applied`.

If needed, inspect the rollback preview and explicitly approve it **while the
installed copy still matches the reviewed newer source**:

~~~sh
python -I -B scripts/update_skill.py rollback-preview --project /path/to/project --client codex --backup-name change-001 --previous-source /path/to/old/skills/configward --next-source /path/to/new/skills/configward
python -I -B scripts/update_skill.py rollback --project /path/to/project --client codex --backup-name change-001 --previous-source /path/to/old/skills/configward --next-source /path/to/new/skills/configward --approve ROLLBACK_DIGEST
~~~

The rollback moves the new installed copy to `candidate/` in the
backup folder, restores `previous/` to the canonical skill location,
and records `state: rolled-back`. This is a **one-shot** rollback:
to update again, use a new reviewed transaction and backup name. An
unexpected local edit, incomplete backup, unsafe linked file, or changed
record blocks rollback rather than overwriting work. Use
`--client claude` to manage the project-local Claude Code copy.

A normal failed operation attempts to restore the prior live copy and never
deletes the preserved skill trees. **An abrupt process or power interruption
between the two directory moves can leave the live skill path temporarily
missing.** Inspect the transaction directory and the `record.json` state
manually before recovery or trying again; do not delete the backup or reuse
the same name. Neither the local record nor directory renames are a secure
sandbox or concurrency lock. Verify native skill discovery in the intended
client after applying or rolling back; no ChatGPT installation is implied.

### Diagnose and restore an interrupted skill update

If an update was interrupted between moving the previous directory into the
backup and activating the staged replacement, the normal skill path may be
missing. From the same trusted ConfigWard checkout and using the original
two reviewed skill bundles, inspect the transaction **without writing**:

~~~sh
python -I -B scripts/recover_skill.py inspect \
  --project /path/to/project --client codex --backup-name change-001 \
  --previous-source /path/to/old/skills/configward \
  --next-source /path/to/new/skills/configward
~~~

The inspector checks the bounded transaction record and exact copies. It
does not execute either skill or print their contents. Only
`status: restore-available` offers a narrowly scoped repair: the installed
skill must be **absent**, the saved `previous/` copy must match the
reviewed old bundle, the `staged/` copy must match the reviewed
new bundle, and the unchanged record must show `state: prepared`.
No extra recovery scratch record, conflicting installed directory or
candidate may exist. Explicitly approve that **current** inspection digest:

~~~sh
python -I -B scripts/recover_skill.py restore \
  --project /path/to/project --client codex --backup-name change-001 \
  --previous-source /path/to/old/skills/configward \
  --next-source /path/to/new/skills/configward \
  --approve RECOVERY_APPROVAL_SHA256
~~~

The restore operation checks the record and files again, moves only the
verified old skill back to its original path and marks the transaction
`recovered`. The staged new version is retained; nothing is deleted.
It does not complete the upgrade, automatically choose a version or activate
an agent. If the record update fails after the directory move, the previous
skill may already be live; the inspector reports
`previous-live-manual-review`. Inspect the saved state manually rather
than guessing whether the first activation ever happened. A successful
recovery is not a reusable transaction; start a new backup name for any
subsequent reviewed update.

Other states, such as a changed backup, a conflicting installed skill, or an
incomplete scratch record, require manual review. Do **not** forcibly rename
or delete them. The digest is a review binding, not cryptographic authority,
a lock, or race-resistant filesystem protection. Use stable trusted sources,
paths and directory ancestors and stop active agents before working with
skills. This applies only to project-local Codex and Claude Code copies, not
to an installed ChatGPT skill.

### General maintenance

Use trusted local workspaces. The installer refuses linked destination
components and existing skill paths. It handles ordinary write failures
without recursively deleting directories, but does not protect against
concurrent filesystem tampering. An interrupted installation may require
manual cleanup.

Installer tests check bundle contents, paths, copies, hashes, preview behavior
and refusal of existing canonical or legacy paths. They do not launch a live
agent session. Confirm native discovery and behavior separately before making
integration or performance claims. Review prompts and outputs before sharing
private data.

References: [Agent Skills specification](https://agentskills.io/specification),
[Codex skills](https://developers.openai.com/codex/skills),
[Claude Code skills](https://code.claude.com/docs/en/skills).
