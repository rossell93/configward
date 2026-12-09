# ConfigWard project handoff

Observed: **2026-12-09 UTC**. Repository: [rossell93/configward](https://github.com/rossell93/configward).
Observed `main`: `2f8614f84a8ee36f19f6c1b557c8432b701e2610` (merged [PR #128](https://github.com/rossell93/configward/pull/128)).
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

The Python source checkout declares **0.5.0 alpha**; its packaged
`plugin.json` declares **0.2.0**. The separately owned ChatGPT private plugin
was last observed as **0.2.2** in the account; its effective installation,
Skill availability and version must be checked in each host. Source versions,
account releases and remote deployments are independent. Earlier host evidence recorded Skill 1.0.0 discovery and plugin
read-back; **recheck in each host**. GitHub changes do not update a copied
Codex/Claude Skill or an installed ChatGPT plugin automatically. Private
plugin availability is not public-directory publication.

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

See [CHANGELOG](CHANGELOG.md), [architecture](docs/architecture.md) and
[CI](https://github.com/rossell93/configward/actions) for details.
Historical source tests are evidence for their **exact SHA**, not a guarantee
for every newer commit or installed package.

## Active work at this observation

1. **Selector consolidated:** #125–#127 are integrated. The optional
   `metadata.configward-required-query-term` withholds mismatched candidates,
   not permissions. It is conservative lexical matching, not language
   understanding. The bundled Skills have **not** opted into this field.
   [Reproducible local checks](https://github.com/rossell93/configward/pull/127#issuecomment-7550804773):
   165 passed, one skipped (optional tokenizer absent), across 166 selected
   unit tests; 12/12 synthetic cross-domain CLI cases, exact byte accounting,
   unchanged inputs. These are not the full local suite or agent trials.
   The final #127 PR-head run [48299476752](https://github.com/rossell93/configward/actions/runs/48299476752)
   passed 15/15; its post-merge run also passed. The observed #128 main revision passed all 15 jobs in [Tests run 48303501055](https://github.com/rossell93/configward/actions/runs/48303501055) and its secure-auth preview.
2. [Issue #122](https://github.com/rossell93/configward/issues/122):
   the 24-session proposed specialist comparison and older 64-session pinned
   competitive study remain **not run**. Bilingual metadata trials improved
   some Spanish matches but introduced false positives; the candidate was
   not distributed. Reuse the recorded query grid and require actual
   reviewed, isolated profiles, explicit authorization for provider calls,
   and independent evaluation before packaging a second Skill or claiming
   performance gains. Do not edit frozen study inputs.
3. [Issue #112](https://github.com/rossell93/configward/issues/112):
   four supervised synthetic artifact demonstrations now use the existing
   workflow, actual host checks and Quality Gate. See recorded evidence:
   [software](https://github.com/rossell93/configward/issues/112#issuecomment-7551005251)
   (7/7 tests), [visual PDF](https://github.com/rossell93/configward/issues/112#issuecomment-7551232868)
   (7/7), [spreadsheet](https://github.com/rossell93/configward/issues/112#issuecomment-7551848553)
   (7/7), and [multimedia](https://github.com/rossell93/configward/issues/112#issuecomment-7552404076)
   (8/8). Each final mapped requirement set passed and a tampered report
   was rejected; six Workflow phases were recorded per exercise. The host
   created and checked the artifacts; ConfigWard checked supplied evidence.
   These are author-operated demonstrations, not independent reviews or
   proof of professional output quality. Do not duplicate domain Skills or
   add validators just to expand feature count. Next, inspect the existing
   evaluation protocols and actual isolated host availability; collect
   independent first-user/agent evidence only within authorized scope.
4. Preserve general Skill **1.0.0**, project-local installer, one-Skill
   plugin package, the **15** existing CLI entry points and synthetic-only
   OAuth policies. Native ChatGPT activation and actual token/cost or
   end-user time savings remain unverified.

No PR was open when the merged #128 revision was observed. This handoff
refresh itself is a proposed documentation change; check live main, PRs and
CI before writing or merging. Use the exact expected head and never force-push
another worker's branch.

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
