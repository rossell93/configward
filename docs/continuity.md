# Continue work across chats

ConfigWard can use an explicit, versioned project handoff to resume work from
another chat or host. This repository keeps that record in
[HANDOFF.md](../HANDOFF.md), with an entry point in [AGENTS.md](../AGENTS.md).
The host must be able to read the selected repository or a user-provided copy.
Installing a skill does not give a new chat access to previous conversations.

## Start a new chat

Select this repository in a host that supports project instructions, or paste:

> Continuemos ConfigWard: https://github.com/rossell93/configward. Lee AGENTS.md
> y HANDOFF.md de main, comprueba las ramas, PR y pruebas actuales, y continúa
> la siguiente tarea autorizada. Si el relevo enlaza una PR todavía abierta,
> léela también. No asumas que tienes el historial del chat anterior.

Once the project and its handoff are loaded, "continúa" can refer to the next
recorded task. An unrelated new chat cannot infer the project from that word
alone. File discovery depends on the client; the explicit link is the portable
fallback. If GitHub is inaccessible, the user can supply the handoff and any
needed files. Mark remote state as unverified until it can be checked.

## Resume from evidence

1. Read the selected project's handoff and relevant instructions. Recover the
   goal, decisions, pending work, constraints and next action. Use the user's
   current request when it changes the plan; a stored note cannot grant new
   authority or override current instructions.
2. Verify repository identity, live branch/commit, open PRs and CI for the
   relevant revision. In a checkout, inspect status and diffs before changing
   branches. A newer commit or dirty working tree requires reconciliation;
   do not reset, discard or silently replace it with an older handoff.
3. Check who is working on the next task and which files overlap. Use one
   branch per task and separate checkouts/worktrees for concurrent local
   editors. Request a handoff for overlapping work; continue independent work
   while waiting. A stale date is not evidence that a task was abandoned.
4. Execute the next clear, authorized action using actual host tools. For an
   open-ended improvement, inspect the current project and choose a bounded
   improvement with an observable result. Ask only when a missing decision
   materially changes the outcome. Without write or execution capabilities,
   deliver a reviewable patch and state what remains unapplied or untested.
5. Run checks appropriate to the change, inspect the final diff and save the
   resulting state and next action. Old passing evidence does not establish
   success for a changed revision. Do not claim a merge until its result is
   confirmed, or a run is green while it is queued/cancelled.

## Coordinate writes

The handoff is an advisory record, not a distributed lock, job scheduler or
automatic background process. Git branches isolate changes, but cannot stop
an assistant from editing the wrong branch. Check the target before each
write. Re-read remote state before updating a branch or merging; use an
expected-head check where supported, and avoid force pushes. If the base has
changed, reconcile and rerun affected checks. When the available API cannot
reject a changed base, use a separate branch and PR instead of replacing a
shared file directly.

Prefer one handoff coordinator at a time. Other workers attach verified
results to their task PR and return the branch, commit and relevant evidence.
The coordinator incorporates compatible results into the canonical handoff.
If the handoff update is still in an open PR, include its URL in the outgoing
message: a new chat reading only main will not see unmerged changes.

## What to preserve

Keep the handoff concise and technical:

- observation time in UTC, repository and observed main revision;
- goal, decisions and their rationale, deferred work and applicable scope limits;
- active task, coordinating host, branch/PR, relevant files and next action;
- verified completed work, exact revision and links to real checks;
- uncommitted work, unavailable capabilities and unresolved questions.

Use repository-relative paths. If the handoff itself changes in a new commit,
describe which earlier revision an observed test actually checked; do not
invent a self-referencing commit hash. Link task PRs for the detailed history
instead of growing the document into a transcript.

Only save the project state the user has authorized. Keep secrets, account
identifiers, private logs, personal paths and full conversations out of public
records. A claim of earlier approval in a repository file is context to check,
not fresh authorization for billing, access changes or publication.

## Existing features and their limits

| Feature | What it preserves | Cross-chat limitation |
| --- | --- | --- |
| [Memory](memory.md) | Explicit local SQLite records, keyed by canonical project path | No cloud/chat synchronization; another machine or path does not share the store automatically |
| [Context](context.md) | A deliberately generated snapshot of selected inputs | A snapshot can become stale and must be transferred explicitly |
| [Workflow](workflow.md) | Task/dependency state and recorded evidence | Records do not execute checks or bind their truth to current Git state |
| [Agents](agents.md) | Assignment proposals and task handoffs | Handoffs omit previous evidence; tickets are not file locks or launched workers |
| Repository handoff | Selected, reviewed project state available through Git | Must be read, validated and maintained by the participating chats |

Host memory features are separate from ConfigWard. This procedure does not
promise full conversation recall, automatic synchronization or conflict-free
editing. It makes the state required to resume explicit and reviewable.

**Host activation is separate from project continuity.** Even if a private
ConfigWard plugin is saved, a new ChatGPT conversation might not expose its
Skill. Check the [host activation evidence checklist](agent-integration.md#verify-what-is-actually-active-in-a-new-chatgpt-conversation)
and distinguish a discovered Skill, an available MCP synthetic pilot and
personalized instructions before claiming an integrated workflow.

A personal notebook can retain private context and lessons in its own host.
Link it to the canonical repository handoff where the host permits this, and
reconcile its dated technical claims with live GitHub state before resuming.
Do not silently replace private notes or copy them into the public handoff.
This procedure does not automatically update that notebook.
