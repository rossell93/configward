# ConfigWard project handoff

Observed: **2026-12-07 18:03 UTC**. Repository:
[rossell93/configward](https://github.com/rossell93/configward).
Observed main: `868aee72917c688f98f77b9ab5cd403af335b4cf`.
Recheck live state before acting; this record is not a lock or new permission.
See [the resume procedure](docs/continuity.md).

## Goal and decisions

Build an independent ConfigWard development workflow that different assistants
can install, use and evaluate. Use ConfigWard's own methodology. Superiority
over other agent workflows remains a goal, not a demonstrated result.

Skill 0.3.0, optional CLI source 0.5.0 alpha and plugin package 0.1.1 are
different components. Reading the skill, installing its complete resources,
native discovery and successful execution are separate checks. One host's
installation does not prove availability in another host.

Public plugin-directory submission is deferred. Do not restart identity,
billing or submission from this record. The full competitive benchmark has
not run; its design and synthetic checks do not prove comparative agent
quality. No new paid model runs, cloud machines or security-setting changes
are part of this continuity task.

## Verified completed work

- [PR 53](https://github.com/rossell93/configward/pull/53): standalone
  ConfigWard skill and project installation without requiring Superpowers.
- [PR 54](https://github.com/rossell93/configward/pull/54): portable plugin
  manifest and reproducible seven-file package with no overwrite.
- [PR 55](https://github.com/rossell93/configward/pull/55): public privacy
  policy and plugin package 0.1.1. Package preparation is not directory
  publication.
- [PR 56](https://github.com/rossell93/configward/pull/56): merged as
  `386818bc3c5602dffa947216f652314822f5d1c6`. The JUnit parser accepts harmless doctype-like log
  text while rejecting actual DTD declarations. PR head
  `6512e94f8186bdd92494dae9beb6d00c53f07392` passed
  [Tests attempt 2](https://github.com/rossell93/configward/actions/runs/47792248152).
  The earlier cancellation is not the final result of that run.
- [PR 57](https://github.com/rossell93/configward/pull/57): integrated the
  change that avoids duplicate push and pull-request CI for feature branches.
- [PR 59](https://github.com/rossell93/configward/pull/59): integrated the
  read-only skill installation integrity check, `scripts/install_skill.py --check`.
- [PR 58](https://github.com/rossell93/configward/pull/58): integrated the
  shared continuity procedure as the observed main above. Its head
  `72e32c893fa7fe06cb0ea35283d70eb8a65fd804` passed
  [Tests attempt 2](https://github.com/rossell93/configward/actions/runs/47826221395).
  These checks describe that revision, not later organization changes.

## Active work and next action

| Task | Coordinating host | Branch / revision | Scope and next action |
| --- | --- | --- | --- |
| Repository organization and shared continuity | Codex | `refactor/repository-layout`, including `refactor/test-layout` at `1415c0069bab5d44891cdc54f57c62bbbc1a533d` | Integrate the 38 Python test moves, CI and source-package paths, documentation index and shorter README. Preserve public guide URLs and the 27 engine modules. Verify the same baseline test IDs and installed-package behavior before integration. Codex coordinates the shared handoff; check the task PR for current evidence. |
| Read-only plugin ZIP check, [PR 60](https://github.com/rossell93/configward/pull/60) | Browser ChatGPT implementation; Codex reviewing | `feat/plugin-package-check`, `1e5c468d1a041431b279553a22d44951a614e078` | Preserve `scripts/package_plugin.py`, its tests and the CI check. The test file becomes `tests/test_plugin_package.py` after organization; reconcile by Git rename tracking. [Tests attempt 4](https://github.com/rossell93/configward/actions/runs/47858613988) ended with 14 passed jobs and macOS/Python 3.11 cancelled without a runner or steps. No merge performed. Investigate CI availability before another retry; do not lower the test matrix to obtain a green result. |
| Optimize comment handling | Browser ChatGPT | `fix/optimize-comment-blocks`, `a3df5379fcb63f4eeacbbbf6894892b379ac283b` | Preserve the implementation, tests and guide. Recheck the latest branch, create/review its PR and verify before integration. No PR was observed for this branch. Its tests become `tests/test_configward_optimize.py` after organization. |

The organization commit above was published by Browser ChatGPT before this
handoff. Its source patch was recovered and compared against the commit;
Codex is continuing that work, not replacing it with a second implementation.
Browser ChatGPT confirmed the handoff and paused overlapping writes. Local
organization checks retained the same 489 test IDs, with no failures and the
same two POSIX-only skips on Windows. The 27 engine modules are unchanged;
browser tests passed 39/39, extension tests 12/12 and the synthetic corpus
52/52. Source-package verification, all 15 installed commands, 17 installed
advanced test files and 19 installed Quality Gate tests passed. These local
checks do not replace the organization PR's cross-platform CI.
Ownership here coordinates work and does not prevent concurrent writes.
Neither chat should rewrite the other's active branch. Use a separate branch
for independent changes and reconcile shared files before integration.

## Capabilities and unresolved points

- Browser ChatGPT reported working GitHub connector tools and no direct Git
  clone because of DNS restrictions. Recheck capabilities in each new host.
- Codex has a local checkout and execution tools. Check its current branch
  and uncommitted changes before continuing; do not assume a clean checkout.
- ConfigWard Memory is explicit local storage, not automatic conversation
  recall. Browser ChatGPT reports a separate personal continuity notebook;
  its contents and native skill installation have not been independently
  verified here. Reconcile any private notebook with GitHub instead of
  treating its older state as current or publishing its contents.
- This handoff is a project-specific documentation workflow. It does not
  update already installed skill copies or add automatic cross-chat syncing.
- Old-branch cleanup has an audit only; branch deletion and main protection
  are not completed. Preserve active task, release and study branches.
- [PR 61](https://github.com/rossell93/configward/pull/61) contains this
  organization work. Its first two CI attempts had 13 successful jobs;
  macOS ARM/Python 3.11 and action-smoke were cancelled without runners.
  CI now selects `macos-26-intel` for the same macOS jobs and Python versions.
  All commands and thresholds remain. This changes architecture coverage:
  full native ARM validation remains pending. See
  [CI coverage](CONTRIBUTING.md#ci-platforms-and-architecture). Check the
  new revision's complete CI before merging; old results do not validate it.
- Moving the engine to `src/` is a separate compatibility project. It needs
  an import, entry-point and installation migration plan; it is not part of
  the test/documentation reorganization.

## Outgoing / new-chat instruction

> Continuemos ConfigWard: https://github.com/rossell93/configward. Lee
> AGENTS.md y HANDOFF.md de main, comprueba las ramas, PR y pruebas actuales,
> y continúa la siguiente tarea autorizada. Revisa también cualquier PR de
> relevo todavía abierta. Conserva los cambios de otros chats y actualiza el
> relevo con resultados comprobados.
