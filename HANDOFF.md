# ConfigWard project handoff

Observed: **2026-12-08 UTC**, before merging this handoff update.
Repository: [rossell93/configward](https://github.com/rossell93/configward).
Observed `main`: `47b879bda0bc6c732f45d5d5e7a8cbfcf2cd9dec`.
This record is dated evidence, not a branch lock, automatic synchronization,
permission to spend money, or proof that a host installed the latest version.
**Recheck GitHub and the current checkout before any edit.**
Resume via [the continuity procedure](docs/continuity.md) and [AGENTS.md](AGENTS.md).

## Goal and boundaries

Build an independent, reproducible ConfigWard development workflow that
coding assistants can use, install and evaluate with observable tests.
Superior agent quality remains an **unproven goal**: synthetic benchmark
agreement is not a paid comparative agent study.

Keep these separate:

- Standalone skill metadata **0.3.0** in `skills/configward/`.
- Optional Python engine source **0.5.0 alpha** (multiple source revisions may
  have the same version string).
- Portable plugin package **0.1.1**; preparation and verification do not imply
  public plugin-directory publication.
- Host-native skill discovery, an installed Python CLI, and access to a
  previous chat are different checks. Neither GitHub updates nor a skill
  copied into Codex/Claude automatically update the ChatGPT host.

Public plugin-directory submission, a full paid competitive study, cloud
spending and changes to host-wide security settings are outside this handoff.
Do not reset or delete old branches or modify another worker's checkout.

## Verified integrated milestones

- [PRs #53–#55](https://github.com/rossell93/configward/pulls?q=is%3Apr+is%3Amerged+53..55):
  standalone skill, project-scoped installation, reproducible plugin package
  and privacy policy.
- [PRs #56–#60](https://github.com/rossell93/configward/pulls?q=is%3Apr+is%3Amerged):
  JUnit parsing, duplicate-CI prevention, project handoff, skill installation
  integrity checking, and plugin ZIP verification.
- [PR #61](https://github.com/rossell93/configward/pull/61):
  test/documentation reorganization. The former 38-test-file coordination
  assignment is completed; do not treat it as an outstanding merge.
- [PRs #62–#64](https://github.com/rossell93/configward/pulls?q=is%3Apr+is%3Amerged):
  Optimize Markdown comments, normalized Unicode context, and Router
  exhaustive-budget regression. Synthetic Router scenarios test
  implementation invariants, not model competitiveness.
- [PR #65](https://github.com/rossell93/configward/pull/65):
  read-only comparison of installed engine files to reviewed source.
- [PR #66](https://github.com/rossell93/configward/pull/66):
  bounded wheel RECORD and console-entry verification.
- [PR #67](https://github.com/rossell93/configward/pull/67):
  separately staged, verified engine wheel installation. Merged main before
  PR #68: `02426d4c99f9fb7227db629447e30ede397485a2`.
- [PR #68](https://github.com/rossell93/configward/pull/68):
  explicit offline engine selection preview/save/resolve, retaining prior
  environments. Merged main:
  `47b879bda0bc6c732f45d5d5e7a8cbfcf2cd9dec`.
  [PR-head Tests](https://github.com/rossell93/configward/actions/runs/47948831832)
  completed **15/15 jobs successfully** for
  `cf02d6646e7a02a5e493a3b4e6ff5142f1fd16c2`.

### CI follow-up, not a code regression claim

[Post-merge `main` Tests](https://github.com/rossell93/configward/actions/runs/47949675901)
attempt 1 finished 14/15 green: macOS Intel/Python 3.11 failed **while
installing build dependencies**, before unit tests ran. Its log shows DNS
resolution failure for `files.pythonhosted.org` when retrieving
`setuptools>=77`. A **failed-jobs-only rerun was requested** (attempt 2).
Check its live conclusion; do not call the post-merge revision green until
the rerun succeeds. Preserve the macOS matrix and test thresholds.

## Current development priorities

1. **Verify the post-merge CI rerun** and record its actual result. A repeated
   network/DNS failure is an infrastructure investigation, not justification
   to remove macOS/Python 3.11 coverage.
2. **Skill update workflow:** `scripts/install_skill.py` currently previews
   installation, installs a new project copy without overwrite, or checks an
   existing copy. It intentionally refuses an existing `configward` skill.
   Design and test a separate, explicitly reviewed upgrade/rollback path
   that preserves local changes and previous copies. Do not silently
   overwrite or claim automatic ChatGPT skill updates.
3. **Engine installation evidence:** use
   [the engine integrity guide](docs/engine-integrity.md) to compare reviewed
   wheels, staged environments and explicit selections on a trusted host.
   A source version string does not identify installed byte-level content.
4. **Architecture and evaluation gaps:** the test matrix uses
   `macos-26-intel`; native macOS ARM CI remains unverified. The full
   comparative agent study and live native-skill discovery remain unverified.
   Moving engine modules to `src/` requires a separate compatibility plan.

For code work, select a bounded issue, inspect live PR ownership and use a
focused branch/PR rather than editing another chat's active branch.
The previous handoff assigned repository layout coordination to Codex; that
assignment concluded with merged PR #61. No permanent coordinator or
cross-chat lock is inferred from this file. Update the handoff after verified
milestones without publishing private user or machine data.

## Continue in a new chat

> Continuemos ConfigWard: https://github.com/rossell93/configward.
> Lee AGENTS.md y HANDOFF.md, comprueba el SHA actual de main,
> las PR abiertas y el CI, y sigue con la siguiente tarea autorizada.
> No confundas código integrado con skill instalada. No sobrescribas ramas
> de otros chats. Aporta cambios y pruebas comprobables.
