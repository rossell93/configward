# ConfigWard project handoff

Observed: **2026-12-08 UTC**, before merging this handoff update.
Repository: [rossell93/configward](https://github.com/rossell93/configward).
Observed `main`: `210c15df319871f6410f3dd03f4feac4c6815b2f`.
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

- This handoff accompanies standalone skill metadata **0.4.0** in
  `skills/configward/` (the observed main above had 0.3.0).
- Optional Python engine source **0.5.0 alpha** (multiple source revisions may
  have the same version string).
- Portable plugin candidate **0.1.2** (observed main: 0.1.1); preparation and verification do not imply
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

- [PRs #69–#74](https://github.com/rossell93/configward/pulls?q=is%3Apr+is%3Amerged):
  reviewed skill update/rollback, interrupted update recovery and fresh
  approval binding. The skill update and recovery scripts are project-local,
  not a ChatGPT host upgrade.
- [PR #75](https://github.com/rossell93/configward/pull/75):
  sequential Runtime result binding.
- [PR #76](https://github.com/rossell93/configward/pull/76):
  optional Router cost/timeout budget diagnostics.
- [PR #77](https://github.com/rossell93/configward/pull/77):
  optional Context selection favoring complementary lexical query coverage.
- [PRs #78–#80](https://github.com/rossell93/configward/pull/78):
  required passing testcase identities, report-to-report regression
  comparison, and reviewer-authored acceptance-to-test evidence mapping.
  These evaluate selected evidence, not the semantic adequacy of assertions.

- [PR #81](https://github.com/rossell93/configward/pull/81):
  read-only quality gate failure diagnosis.
- [PRs #82–#83](https://github.com/rossell93/configward/pull/83):
  selective sequential and parallel advisory recovery proposals.
- [PRs #84–#85](https://github.com/rossell93/configward/pull/85):
  context serialization and lexical ranking work reductions, with
  deterministic equivalence checks and a local synthetic timing comparison.
- [PR #86](https://github.com/rossell93/configward/pull/86):
  explicit bounded skill recommendations using lexical coverage and
  original SKILL.md byte budgets, not semantic or safety certification.

### Verified baseline and current change

[Main after PR #85](https://github.com/rossell93/configward/actions/runs/48058460633)
completed **15/15 jobs successfully** for revision
`3989771e44dd4f9e89b4b598683fc13747968436`.
[PR #86 head CI](https://github.com/rossell93/configward/actions/runs/48059481708)
completed **15/15 jobs successfully**. GitHub confirmed the merge into
the observed main revision above. Its [post-merge CI](https://github.com/rossell93/configward/actions/runs/48060287963)
had 14/15 successful jobs with macOS Intel/Python 3.13 still running at
the observation; recheck the final result.

The current change connects existing optional engine commands to the
standalone skill reference and bumps the skill and portable plugin versions
without adding a new engine feature. Local checks used the checksum-verified
PR #86 source archive and wheel. The changed skill passed strict metadata
review, 79 focused skill/installer/plugin tests, and the 622-case full suite
(5 optional dependency skips, no failures). A temporary project for each
of Codex and Claude Code verified installation of the previous bundle,
update to the candidate (all five resources exact), and rollback.
The seven-entry plugin candidate matched the reproducible package. A
synthetic local Git project produced actual failing and passing pytest
JUnit reports; the installed engine's diagnose command returned blocked
and passed respectively. No live agent ran, and no existing user's skill
was changed. Verify this change's own PR and resulting main CI.

## Current development priorities

1. **Finish and use the updated skill:** verify the actual PR and its CI,
   integrate only the reviewed green revision, and verify post-merge CI.
   Prepare a reviewed package from that revision; confirm native client
   discovery and CLI availability separately on the intended host.
2. **Practical evaluation:** use the existing
   [competitive study design](bench/competitive-01/README.md) to compare
   matched tasks and actual retained outcomes; start with offline fixture
   pilots and do not invent live-agent results. Obtain authorization for
   paid provider sessions. Prioritize improvements that address observed
   failures or measured inefficiency instead of adding test counts alone.
3. **Engine and skill installation evidence:** compare reviewed wheel and
   skill bytes, stage upgrades and explicitly select verified environments
   on a trusted host. See [engine integrity](docs/engine-integrity.md) and
   [agent integration](docs/agent-integration.md). GitHub changes do not
   automatically update ChatGPT.
4. **Evaluation and architecture gaps:** native macOS ARM CI, live native
   skill discovery and a full comparative agent study remain unverified.
   Keep the existing matrix and thresholds. Moving engine modules to
   `src/` requires a separate compatibility plan.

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
