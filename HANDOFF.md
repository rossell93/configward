# ConfigWard project handoff

Observed: **2026-12-08 UTC**, before merging this handoff update.
Repository: [rossell93/configward](https://github.com/rossell93/configward).
Observed `main`: `a45da9cdd57dce6695d34febd9590fefc9d45b7e`.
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

- This handoff accompanies the **1.0.0** standalone skill promotion in
  `skills/configward/` (observed main: 1.0.0-rc.1).
- Optional Python engine source **0.5.0 alpha** (multiple source revisions may
  have the same version string).
- Portable plugin promotion **0.2.0** (observed main: 0.1.9); preparation
  and private installation do not imply public plugin-directory publication.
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

- [PR #87](https://github.com/rossell93/configward/pull/87): skill 0.4.0
  with practical, capability-checked use of existing optional engine routes.
- [PR #88](https://github.com/rossell93/configward/pull/88): skill 0.5.0
  Universal Workflow, with task-scaled effort and cross-domain guidance.
- [PR #89](https://github.com/rossell93/configward/pull/89): skill 0.6.0
  Intelligent Tool Selection, with output fidelity, authorized capabilities,
  purposeful fallback and uncertain-write reconciliation.

- [PR #90](https://github.com/rossell93/configward/pull/90): skill 0.7.0
  Artifact Quality Control, including final-file checks and explicit
  distinction between measured, visual and unavailable evidence.

- [PR #91](https://github.com/rossell93/configward/pull/91): skill 0.8.0
  Learning & Recovery, including selective resumption, scoped lessons and
  the existing explicitly verified JSON repair history route.

- [PR #92](https://github.com/rossell93/configward/pull/92): skill 0.9.0
  Adaptive Intelligence, with evidence-triggered mode adjustment, selective
  verification and stop conditions.

- [PR #93](https://github.com/rossell93/configward/pull/93): consolidated
  skill 1.0.0-rc.1 and plugin 0.1.9 with unchanged command reference and
  version-neutral CI ZIP names.

### Verified baseline and current change

RC1 [PR CI](https://github.com/rossell93/configward/actions/runs/48090925228)
and [post-merge CI](https://github.com/rossell93/configward/actions/runs/48092351937)
each completed **15/15 jobs successfully**. Main is the reviewed merge above.
RC1 native discovery was observed in ChatGPT. The source distribution and
portable plugin from PR #93 have been checksum-verified; all seven plugin
entries match the extracted source, and the saved prior acceptance pilot's
twelve artifact hashes were checked. The eleven representative scenarios are
covered by eight synthetic local functional exercises and three local boundary
simulations (nine recorded in the prior pilot; two exercised in the current
validation). The two new cases deny an unauthorized mode change on a disposable
Linux file and complete a subtotal with an unknown delivery date, keeping the
confirmation unsent. These are not independent assistant trials or proof of
real external account permissions or interactive behavior.

The promotion changes only skill version metadata (1.0.0), plugin version
and presentation (0.2.0), and documentation. No engine or workflow behavior
change is intended. Verify the promoted source, package, tests, installation,
PR/main CI and native discovery separately before calling the release stable.
No paid provider calls or public plugin submission are authorized by this
record. No comparative agent-quality result or token saving is established.
See [release acceptance](docs/agent-integration.md#release-acceptance).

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
4. **Finalize the 1.0 promotion:** verify the promotion PR and subsequent
   main CI, exact private plugin content and native discovery of 1.0.0.
   Keep the RC1 local acceptance evidence and independent comparison results
   separate; do not treat simulated access as a real account permission test.
   Native macOS ARM CI, the next version's host discovery and a full comparative
   agent study remain separate checks. Keep the existing matrix and thresholds.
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
