# ConfigWard project handoff

Observed: **2026-12-09 UTC**. Repository: [rossell93/configward](https://github.com/rossell93/configward).
Observed `main`: `7e6fabd22015d648904c9ccc028eb5690fcc4625` (merged [PR #117](https://github.com/rossell93/configward/pull/117)).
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

The Python source checkout declares **0.5.0 alpha**; the portable private
skills plugin is **0.2.0**. Versions, installations and deployments are
independent. Earlier host evidence recorded Skill 1.0.0 discovery and plugin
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

See [CHANGELOG](CHANGELOG.md), [architecture](docs/architecture.md) and
[CI](https://github.com/rossell93/configward/actions) for details.
Historical source tests are evidence for their **exact SHA**, not a guarantee
for every newer commit or installed package.

## Active work at this observation

1. [PR #118](https://github.com/rossell93/configward/pull/118):
   condense this stale handoff into a current, focused engineering snapshot.
   The observed branch is not yet a merged release; check PR-head CI,
   code review and updated live main before integration.
2. [Issue #112](https://github.com/rossell93/configward/issues/112):
   consolidation of Core usability, real first-user steps and verified
   code overlap. [Feedback issue #1](https://github.com/rossell93/configward/issues/1)
   provides a safe, synthetic source-checkout exercise. Actual independent
   first-time-user outcomes **have not** been collected.
3. The 15 legacy-compatible commands, Skill 1.0.0, private plugin 0.2.0
   and synthetic-only remote OAuth scope must remain stable. New public
   modules and claims of measured agent superiority are out of scope.

There were no other open PRs at this observation. Do not infer this remains
true later; inspect GitHub immediately before a merge and use the exact
expected head SHA. Never force-push another worker's branch or reset their
checkout.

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
