# ConfigWard project handoff

Observed: **2026-12-09 UTC**, before merging this handoff update.
Repository: [rossell93/configward](https://github.com/rossell93/configward).
Observed `main`: `e6fd72317d8fcba2690cce05198d79f9fde49221`.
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

- Standalone skill **1.0.0**, integrated into the observed main revision and
  discovered and read in ChatGPT.
- Optional Python engine source **0.5.0 alpha** (multiple source revisions may
  have the same version string).
- Portable plugin **0.2.0**, saved and read back in the private ChatGPT plugin.
  Private installation does not imply public plugin-directory publication.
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

- [PR #94](https://github.com/rossell93/configward/pull/94): promoted the
  reviewed standalone skill to 1.0.0 and portable plugin to 0.2.0; workflow
  instructions and all four supporting skill files unchanged from RC1.

### Verified baseline and current host evidence

The 1.0.0 promotion [PR CI](https://github.com/rossell93/configward/actions/runs/48100926072)
and [post-merge CI](https://github.com/rossell93/configward/actions/runs/48101963317)
each completed **15/15 jobs successfully**. Main is the reviewed merge above.
The private plugin 0.2.0 was read back with its manifest and five exact skill
resources, and the host subsequently discovered and read skill **1.0.0**.
This closes the standalone workflow promotion gate; the engine remains alpha.

The promotion retains the RC1 local acceptance evidence (eight synthetic
functional exercises and three local boundary simulations, eleven scenarios).
The promotion PR records 622 regression cases (617 passed, five optional
dependency skips), 52/52 exact synthetic configuration benchmark results,
strict skill review and temporary project-local Codex/Claude installation,
upgrade and rollback checks. These are not independent agent comparisons,
actual account-authorization trials or measured model token savings.

### Temporary engine activation

A later ChatGPT task downloaded the Python distributions artifact
`16185139020` from the successful main run above. Both archive digests
matched its checksums; 108 Python, package and skill source files matched
the previously reviewed local promotion source byte for byte. The exact
wheel SHA-256 is
`8e6d9808240b1845f0b229d1d5d23c29fae0d5309579975f92671b309f3352dd`.
The engine payload fingerprint is
`6d915dcbbb7d8541ab427892e11f19f59cfcd744038ef0af4f01a9dc53c848d9`.

Using the existing offline installer with source verification, the task
created a separate Python 3.13 environment. Wheel preflight reported exact
payload, RECORD and entry-point checks; installed payload comparison also
reported exact. Explicit engine selection preview, save and resolve worked;
the resolved launcher returned 0.5.0 and listed fifteen core tools.

Observed smoke checks: Doctor found a synthetic JSON syntax error and two
trailing-comma repair coordinates. Compare first reported incomplete coverage
for HTTP entries without a required explicit transport; after correcting the
synthetic inputs it reported complete coverage, one changed URL and one
missing server. Heal preview/export/verify produced a separate valid JSON
copy with exactly two commas removed and the original source hash unchanged.
Optimize reviewed the actual 6,298-byte 1.0.0 entry point with complete
coverage, no duplicate paragraph groups and no warnings. These are observed
local tool results, not network or client-compatibility certification.

The temporary environment contains the core wheel only: optional skills,
MCP, tokenizer and semantic dependencies were not installed. Strict skills
review in that environment explicitly refused the missing optional extra.
No MCP server was launched, no external endpoints were contacted by the
engine, and no global client configuration was changed. Do not assume the
temporary environment survives across chats or exposes native ChatGPT MCP
tools. Recheck the selected executable and relevant capabilities on each
new host. See [engine integrity](docs/engine-integrity.md) and
[local MCP integration](docs/mcp-server.md).

## Native remote pilot milestone (2026-12-09)

PRs [#96](https://github.com/rossell93/configward/pull/96) and
[#97](https://github.com/rossell93/configward/pull/97) integrated the synthetic
HTTP pilot and task-level competitive reporting. PRs
[#99](https://github.com/rossell93/configward/pull/99) through
[#104](https://github.com/rossell93/configward/pull/104) added local content
review, strict signed-token policy, authenticated HTTP preview, OAuth metadata
preflight, pinned signing-key selection and a separate authenticated
synthetic-only pilot. The observed main revision above has 19/19 successful
checks and no open PRs at the time of this observation.

Both native ChatGPT connections were exercised, including an actual OAuth
code exchange, the approved `configward:review` scope, and four successful
review operations. The subsequent live parity check compared 18 supported
sample/operation pairs (36 native calls), with identical diagnostic reports
apart from the expected transport scope and notice fields. See
[authenticated pilot evidence and routing](docs/mcp-oauth-pilot.md).
No private-data transport was enabled, no competitive agent trials were
run, and no paid services or global permission changes were requested.
The private provider configuration, user identity and deployment credentials
must remain outside this public handoff. Recheck tool availability and
actual authorization in each new chat; a short-lived access token may expire.

The next bounded work is to test workflow usefulness with practical scoped
tasks and retain measured evidence. Prefer the authenticated route for its
approved synthetic examples when relevant, keep real-data review local, and
only expand remote input after an independent privacy, resource-limit,
revocation and key-lifecycle review. The paired competitive study still needs
actual matched, isolated agent profiles; do not claim superiority from
synthetic tool parity.

## Current development priorities

1. **Use the 1.0 workflow in practical tasks:** choose concrete deliverables,
   inspect the final results and record failures or unnecessary work. Improve
   the workflow from evidence rather than increasing instruction size or
   regression counts without a user-visible benefit.
2. **Make engine use reproducible across hosts:** use the reviewed wheel,
   offline installer and explicit engine selection; verify each actual tool
   before invocation. Native MCP includes the local stdio development preview and two separate
   remote synthetic pilots, one authenticated. The latter is not a remote
   project analyzer. Do not expose the local project server to untrusted
   clients or send real inputs to either pilot.
3. **Practical evaluation:** use the existing
   [competitive study design](bench/competitive-01/README.md) when independent
   agent sessions can be run with matched conditions and retained evidence.
   Obtain authorization before paid provider calls. No superiority or cost
   savings have been established.
4. **Keep release boundaries explicit:** skill 1.0.0 and private plugin 0.2.0
   are distinct from the alpha engine. Native macOS ARM CI, real native
   Codex/Claude MCP use and a full comparative agent study remain separate
   checks. Keep existing test thresholds; moving engine modules to `src/`
   requires a separate compatibility plan.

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
