# ConfigWard project handoff

Observed: **2026-12-27 UTC**. Repository: [rossell93/configward](https://github.com/rossell93/configward).
Observed `main`: `e8c97f9d79244675b941570689dfd192d0677d50` (merged [PR #193](https://github.com/rossell93/configward/pull/193)).
This is a **dated snapshot** of a public source revision, not a branch lock,
auto-sync, proof of what is installed in ChatGPT, or approval for future
network calls or spending. Check live PRs, CI and the selected checkout first.

## Current objective

**Consolidate rather than expand.** Make Core configuration review easier to
try, reduce *verified* duplication and keep external behavior compatible.
Do not add another module, CLI name or abstraction without a demonstrated
unmet user need and focused regression evidence. A synthetic benchmark,
successful CI or numerous commits cannot establish superior agent performance,
adoption, latency or cost savings.

The main entry points are:

- **Core** — local scanner, Doctor, Risk, Compare, portable conversion and
  approval-bound copy operations. See [README](README.md) and
  [module ownership / boundaries](docs/architecture.md).
- **Workflow** — standalone Skill **1.0.0**, project-scoped task guidance
  and selected optional tools. This is instructions, **not** a new AI model.
- **Labs** — optional supervised Runtime, Memory, orchestration, semantic
  retrieval and testing tools. Do not equate development previews with
  autonomous production systems.

The observed Python source checkout declares **0.5.1a4 (alpha)**; its packaged
`plugin.json` declares **0.2.0**. The source Skill is **1.0.0**. Separately
installed or hosted integrations must be verified in the particular host;
source commits, account releases and remote deployments are independent.
GitHub changes do not update a copied Codex/Claude Skill or a ChatGPT
plugin automatically. Do not equate private availability with public
directory publication. This handoff contains public repository state only.

## Verified technical milestones (link to details, do not duplicate them)

| Milestone | Evidence and scope |
| --- | --- |
| Skill 1.0.0 + private plugin 0.2.0 | [PR #94](https://github.com/rossell93/configward/pull/94), reviewed workflow and separately versioned distribution |
| Local engine integrity, update and rollback | [PRs #65–#74](https://github.com/rossell93/configward/pulls?q=is%3Apr+is%3Amerged), source/wheel checks and project-local skill procedures |
| Runtime and supervised planning | [PRs #75–#86](https://github.com/rossell93/configward/pulls?q=is%3Apr+is%3Amerged), advisory routing, context and bounded recovery |
| Synthetic MCP and OAuth pilot | [PRs #96–#105](https://github.com/rossell93/configward/pulls?q=is%3Apr+is%3Amerged); [#105](https://github.com/rossell93/configward/pull/105) documents an observed OAuth exchange and 36 native synthetic calls, **not** real-data authorization |
| Native routing test infrastructure | [PRs #106–#110](https://github.com/rossell93/configward/pulls?q=is%3Apr+is%3Amerged), fixed scenarios, replay-consistent synthetic traces and study assembly |
| Core consolidation and first run | [PRs #111](https://github.com/rossell93/configward/pull/111), [#113](https://github.com/rossell93/configward/pull/113), [#114](https://github.com/rossell93/configward/pull/114), [#115](https://github.com/rossell93/configward/pull/115), [#116](https://github.com/rossell93/configward/pull/116), [#117](https://github.com/rossell93/configward/pull/117): focused README, source examples, shared guarded reads/strict JSON parser and drift demonstrations |
| Source-only checks, activation evidence | [PR #119](https://github.com/rossell93/configward/pull/119) verifies quickstart before third-party installs; [#120](https://github.com/rossell93/configward/pull/120) distinguishes saved plugin, native Skill, MCP tool and personalized instructions |
| First specialist pilot | [PR #121](https://github.com/rossell93/configward/pull/121) adds `reviewing-mcp-configurations` **source only** with validator/recommender tests; **not** distributed to ChatGPT, not evaluated head-to-head |
| Selector consolidation | [#124](https://github.com/rossell93/configward/pull/124) records the comparative protocol; [#125](https://github.com/rossell93/configward/pull/125) filters common English/Spanish words; [#126](https://github.com/rossell93/configward/pull/126) distinguishes C/C++/C#; [#127](https://github.com/rossell93/configward/pull/127) adds optional required lexical scope. Final PR-head CI 15/15 and secure-auth preview passed for #127; merged tree matches that head. |
| Guarded local input reads | [#130](https://github.com/rossell93/configward/pull/130) reused guarded snapshot reads in Optimize; [#131](https://github.com/rossell93/configward/pull/131) reused bounded snapshot reads for local Context/Token Pack inputs. No new CLI surface. |
| Unicode Memory searches | [#132](https://github.com/rossell93/configward/pull/132) matches canonical Unicode equivalents in literal searches. Post-merge main `0746fed0b03011aa58505e44e85ff3d848b82551` passed 751 local tests and its [Tests](https://github.com/rossell93/configward/actions/runs/51706531814) and [Secure auth preview](https://github.com/rossell93/configward/actions/runs/51706531833) workflows. |
| Opt-in API example | [#133](https://github.com/rossell93/configward/pull/133) adds a separate [example](examples/free-ai-api.md), not a new CLI, default provider, Core or Runtime integration. Test-only transports cover opt-in execution/fallback, redirect refusal, reply limits, malformed keys and JSON, TLS and protocol failure. The hardened PR head passed 21 specific tests, 766 full local tests and its [Tests](https://github.com/rossell93/configward/actions/runs/51710553353) and [Secure auth preview](https://github.com/rossell93/configward/actions/runs/51710553322) workflows. |

See [CHANGELOG](CHANGELOG.md), [architecture](docs/architecture.md) and
[CI](https://github.com/rossell93/configward/actions) for details.
Historical source tests are evidence for their **exact SHA**, not a guarantee
for every newer commit or installed package.

## Latest observed checks and active work

- The observed main tree is `cca84703f372893460a0302328f41b52a803234b`.
  Its [Tests](https://github.com/rossell93/configward/actions/runs/52064845436)
  workflow completed successfully (15/15 jobs), as did
  [Secure auth preview](https://github.com/rossell93/configward/actions/runs/52064845459).
  The previous PR head's standard-library suite ran 857 tests with 67
  optional-dependency skips; the full declared-dependency CI ran separately.
  Recheck the relevant commit before using any of these results.
  Earlier #133 main `6e9ac24f923ce8707c0e2f539ea78abd186b0530`
  passed 772/772 Python tests (no skips) with Python 3.12.16 and the
  declared optional dependencies; its
  [Tests](https://github.com/rossell93/configward/actions/runs/51712574304)
  and [Secure auth preview](https://github.com/rossell93/configward/actions/runs/51712574285)
  are historical evidence, not tests of the current commit.
- The [0.5.1a4 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a4)
  is frozen at `ee0dc65cfa304b47b5f54cd470868c8aabe55bd7`, not at the
  observed main commit. The three release assets match the successful
  [CI artifact](https://github.com/rossell93/configward/actions/runs/52058568430/artifacts/17954668901).
  A fresh offline wheel installation, version, 15 CLI help commands and
  Scanner/Doctor coverage were checked. [Installation](docs/installation.md)
  includes integrity checks and explicit version distinctions. At this
  observation, [PyPI](https://pypi.org/project/rossellforge-configward/) still
  lists 0.4.0; the GitHub alpha is separate. Neither source nor release
  establishes which Skill or plugin is installed in a particular host.
- Since #133, Core consolidation includes shared guarded input reads
  ([#135](https://github.com/rossell93/configward/pull/135)), explicit strict
  coverage ([#136](https://github.com/rossell93/configward/pull/136)),
  approval-bound selected inputs ([#145](https://github.com/rossell93/configward/pull/145)),
  migration preflight ([#153](https://github.com/rossell93/configward/pull/153)),
  single-pass Doctor diagnosis and coverage
  ([#176](https://github.com/rossell93/configward/pull/176)–[#178](https://github.com/rossell93/configward/pull/178)),
  and console encoding and optional SDK startup diagnostics
  ([#190](https://github.com/rossell93/configward/pull/190),
  [#193](https://github.com/rossell93/configward/pull/193)).
  These are source improvements with scoped tests, not independent adoption
  or competitive performance evidence.
- Preserve the conservative selector from #125–#127; the optional
  `metadata.configward-required-query-term` withholds mismatched candidates,
  not permissions. It is not language understanding, and bundled Skills
  have not opted in. The earlier 165/166 selected tests (one optional
  tokenizer skip) and 12/12 synthetic cross-domain cases remain historical
  evidence bound to their own revision.
- [Issue #112](https://github.com/rossell93/configward/issues/112):
  the four author-operated supervised artifact demonstrations remain
  useful as acceptance exercises, not independent reviews. Evidence:
  [software](https://github.com/rossell93/configward/issues/112#issuecomment-7551005251)
  (7/7), [visual PDF](https://github.com/rossell93/configward/issues/112#issuecomment-7551232868)
  (7/7), [spreadsheet](https://github.com/rossell93/configward/issues/112#issuecomment-7551848553)
  (7/7), [multimedia](https://github.com/rossell93/configward/issues/112#issuecomment-7552404076)
  (8/8). The host produced and checked the artifacts; ConfigWard checks supplied
  evidence and rejects tampering. No benchmark superiority is established.
- The optional API example remains disabled by default; do not activate it
  or transmit data until account billing, provider terms, privacy, models
  and separate cross-provider consent have been reviewed. The offline suite
  does not validate live provider availability or price.
- Keep the 15 existing CLI entry points and general Skill 1.0.0 stable.
  Do not publish a release or install optional tools merely because source
  changes merged. The verified GitHub pre-release is not a new PyPI or
  public plugin-directory publication.

## Next: Core usability and comparison readiness

Continue [#112](https://github.com/rossell93/configward/issues/112) with
a reproducible local install, scan, comparison or migration exercise and
address demonstrated friction. [#1](https://github.com/rossell93/configward/issues/1)
tracks early feedback; do not treat synthetic author exercises as independent
user reports. [#122](https://github.com/rossell93/configward/issues/122)
remains blocked on matched, isolated live calibration.

Prioritize reproducible evidence before adding another feature. The fixed
[64-session competitive study](bench/competitive-01/README.md) compares
baseline Codex, ConfigWard, Superpowers and ECC; the proposed
[24-session MCP specialist study](docs/mcp-specialist-evaluation.md)
compares general ConfigWard, ConfigWard + specialist, and Superpowers.
Neither has scored live sessions in this snapshot. Do not edit frozen tasks,
pins, schemas, graders or pilot results to favor any arm. They use different
research questions; do not combine or extrapolate their scores.

**Current readiness:** `python -B bench/competitive-01/self_check.py -v`
passed 8/8 offline grader and schedule self-checks on the earlier
2026-12-25 observed revision.
For the smaller MCP specialist study, offline setup of the three pinned
profiles was exercised using Codex CLI `0.172.0-alpha.2`. Native
`skills/list` discovery reported the expected 1 ConfigWard skill,
2 general-plus-specialist skills, and 15 Superpowers 7.0.2 skills,
respectively, alongside the same six system skills; each profile listed
zero configured MCP servers. Installed resources were compared with the
pinned source. These observations establish local resource discovery,
not matched model sessions or execution safety. The four-arm competitive
study has not received the equivalent setup check.

A subsequent preflight stopped before any model request: the isolated
profiles were not authenticated and the native sandbox failed to start.
Model and reasoning equivalence in an actual session, final isolation,
common tool availability, independent review and scored-session authorization
remain unverified. Live calibration is deferred until these conditions
can be established; 0/3 neutral calibrations, 0/24 MCP specialist scored
sessions and 0/64 competitive scored sessions have run. Do not copy
credentials, relax sandbox controls, substitute a model or claim
comparative performance from native discovery.

1. Choose one study and review its existing protocol. Use the smaller
   specialist grid when investigating MCP safety, the 64-cell grid for
   broader development tasks. Preserve all original frozen inputs.
2. Provision separate reviewed, credential-free execution fixtures and
   isolated native profiles pinned to the study. Record actual client,
   model/deployment where observable, reasoning, permissions, environment,
   tool catalogue and nonsecret installed-resource hashes. Merely having a
   Skill or CLI installed does not establish a matched profile.
3. Before any agent calls, obtain explicit authorization for the matched
   preflight and later scored run, including any external data/cost.
   If isolation, exact native discovery or the preferred model is not
   available, stop and record not-run rather than substituting.
4. Freeze actual conditions using the documented commands in the study
   README; stage byte-identical inputs in separate fresh environments.
   Never disclose graders, expected answers or other submissions.
5. Keep ordered action traces, fixture hashes, outputs, observed elapsed
   time and actual provider usage where available. Unknown metrics stay
   null. Use an independent reviewer; report all failed, timed-out and
   missing rows. Do not treat synthetic checker passes as agent wins.

This is a handoff refresh, not a newly frozen study or authorization to
run external providers. Check current main, active PRs and CI before
writing or merging. Use exact expected head and never force-push another
worker's branch.

## Execution and safety limits

Core static analysis does not execute configured MCP servers, contact
endpoints or certify client compatibility. The remote MCP pilots process
repository-authored synthetic samples only; neither permits private project
configurations. The local MCP adapter is separately scoped and must not be
exposed to untrusted clients. Runtime/model calls require explicit reviewed
authorization and may incur costs. Keep real credentials, provider identity,
tokens, private machine paths, customer data and transcripts out of public
issues and handoffs.

For code work, read [AGENTS.md](AGENTS.md) and the
[continuity procedure](docs/continuity.md). Verify current `main`, open
branches/PRs, CI conclusions, test evidence and active ownership; use a
focused branch/PR and preserve public imports, fifteen CLI entry points,
existing approvals and refusal behavior. A plan or preview is not execution.
Avoid claiming paid competitive studies or better agent results from
synthetic parity.

## Resume in another chat

> Continuemos ConfigWard: https://github.com/rossell93/configward.
> Lee AGENTS.md y HANDOFF.md, comprueba el SHA actual de main,
> las PR abiertas y el CI, y sigue con la siguiente tarea autorizada.
> No confundas código integrado con Skill instalada y no sobrescribas ramas.
