# ConfigWard architecture and consolidation baseline

**Scope:** Python 0.5.1a5 alpha candidate source, skill 1.0.0 and portable plugin 0.2.0.
**Snapshot reviewed:** `main` commit `faf1409b545159763b5f33f81c66994d5c7ea0c7`
(2026-12-09). This is an ownership/inventory review, **not** a claim that
every optional integration is production-ready.

## The product is one toolkit, not twenty-seven separate products

The repository currently declares **27 top-level Python modules** in
`pyproject.toml`, with **15 legacy-compatible console entry points** and a
single opt-in `configward --tool NAME` launcher. Keeping modules at the
repository root preserves existing imports, installer contracts and CLI
entry points; the filename layout is **not** itself a benchmark for quality.

The three areas below describe **purpose and user visibility**, not separate
releases or automatic permissions. All source modules belong to the same
alpha engine; the standalone Skill and portable plugin have independent
versions.

| Area | Recommended entry | Boundary |
| --- | --- | --- |
| **Core** | `configward /path --json`, plus selected Doctor/Risk/Compare/Convert/Migrate/Skills tools | Local, bounded configuration inspection; reviewed copy operations are opt-in |
| **Workflow** | Standalone Skill; optional `workflow`, `assist` and evidence commands | User-directed planning and verification, not autonomous execution |
| **Labs** | Explicit advanced guides or commands only | Optional context, memory, agent execution previews and experiments; no implicit network or provider calls |

A new user should be able to complete a Core scan without learning the
Workflow and Labs systems. `configward --tools` groups the existing launcher
names for readability and changes no dispatch target or behavior.

## Module ownership: every declared Python module

These are **responsibility boundaries**, not promises of universal format
support or certification. Source module names are deliberately retained for
compatibility until a migration is separately approved.

| Area | Module | Responsibility |
| --- | --- | --- |
| Core | `configward.py` | File discovery, bounded syntax/shape scanner and explicit tool dispatch |
| Core | `configward_doctor.py` | Read-only diagnostic explanation and repair coordinates |
| Core | `configward_risk.py` | Static risk indicators and coverage semantics |
| Core | `configward_convert.py` | Portable, constrained MCP format conversion |
| Core | `configward_compare.py` | Read-only literal client/server comparison |
| Core | `configward_migrate.py` | Approval-bound portable new-copy migration and verification |
| Core | `configward_heal.py` | Approval-bound, copy-only trailing-comma repair |
| Core | `configward_skills.py` | Skill metadata/resource validation and optional recommendations |
| Core | `configward_mcp.py` | Explicit read-only local stdio MCP adapter |
| Workflow | `configward_optimize.py` | Instruction inventory and duplicate review |
| Workflow | `configward_workflow.py` | Planned tasks, dependencies and recorded evidence |
| Workflow | `configward_agents.py` | Proposed assignments, handoffs and recorded results |
| Workflow | `configward_assist.py` | Explicit routing between local checks and supervised previews |
| Workflow | `configward_dashboard.py` | Static rendering of selected diagnostics and evidence |
| Workflow | `configward_quality_gate.py` | Revision-bound test evidence and acceptance policies |
| Labs | `configward_memory.py` | Optional explicitly managed local records |
| Labs | `configward_learning.py` | Scoped history of approved, verified repairs |
| Labs | `configward_context.py` | Task-bound context retrieval/preparation and budgets |
| Labs | `configward_semantic.py` | Optional local-model semantic ranking |
| Labs | `configward_token_pack.py` | Optional local tokenizer exact-budget packing |
| Labs | `configward_router.py` | Caller-supplied constraints and advisory provider choice |
| Labs | `configward_runtime.py` | Supervised external-client invocation and preview |
| Labs | `configward_runtime_batch.py` | Sequential advisory execution and recovery |
| Labs | `configward_runtime_parallel.py` | Parallel advisory execution and recovery |
| Labs | `configward_orchestrator.py` | Coordination of explicit context, routing and Runtime approval |
| Labs | `configward_benchmark.py` | Synthetic configuration scoring against labeled cases |
| Labs | `configward_agent_benchmark.py` | Imported paired agent observations and reporting |

Total: **9 Core + 6 Workflow + 12 Labs = 27**. Many modules have dedicated
tests under `tests/`; test presence does **not** establish adequate client
coverage, real agent utility, or complete authorization auditing.

## Suspected overlaps: preserve the boundaries until proven redundant

- **Doctor vs Heal:** diagnostics are read-only; Heal proposes a separate
  authorized copy. Combining these without maintaining the approval boundary
  would be a regression. Both already reused the bounded comma detector,
  but independently reconstructed candidate text and calculated line/column
  coordinates. They now reuse the same private text helper, which requires
  strictly increasing in-range comma offsets. A duplicated detected offset
  previously produced a duplicate Doctor edit, and an out-of-range offset
  could raise an unhandled Heal `IndexError` in an injected-detector regression.
  The shared helper fails closed in both previews; valid BOM/CRLF/Unicode
  coordinates and exact candidate bytes remain equivalent. Heal still owns
  risk review, approval binding, byte invariants and new-copy publication.
  Heal and Migrate also resolve the parent directories of selected copy
  paths. On Python 3.12, an actual cyclic parent previously caused Heal's
  preview/export/verify and Assist repair to emit a traceback containing the
  path, unlike Migrate's redacted error. Heal now applies the same narrow
  error boundary; no copy is created and ordinary approval rules remain.
- **Convert vs Compare vs Migrate:** the first translates a portable subset,
  the second reports drift and incomplete coverage, and the third prepares a
  reviewed migration. Assess shared parsing helpers, but do not merge their
  permission/error behavior without contract tests.
  Verified consolidation candidate: Convert's CLI previously implemented its
  own input `open/read` while Compare used the hardened
  `configward_quality_gate._read`. They now share that regular-file,
  size-bounded snapshot path. The parser and portable conversion policy
  remain independent because their allowed inputs and output contracts differ.
  Migration previously performed an extra reference parse and converted each
  changed server again after full portable conversion. It now reuses the
  parsed, validated converter output and private Codex renderer for individual
  fragments. The three-change pilot reduced full conversion calls from four
  to one and comparison mapping parses from five to four; a 64-addition
  fixture reduced conversion calls from 65 to one. The final candidate full
  TOML comparison, independent reference comparison, scanner and approval
  binding remain unchanged. These are deterministic work counts, not a
  general timing or security claim.

  A local synthetic boundary audit confirms why the remaining input policies
  are deliberately separate. Convert and Compare already share literal text
  and HTTP URL validators, but Compare supports selected literal environment
  and header maps without reproducing the values in its report; Convert and
  Migrate refuse to copy nonempty maps. Compare accepts explicit VS Code
  configurations; Convert and Migrate do not. Convert accepts explicitly
  empty Codex inheritance fields (such as `env_vars=[]`) while Compare
  marks them unassessed and Migrate refuses the incomplete selected review.
  Compare also bounds the selected server count and server-name length.
  Convert requires explicit MCP-only extraction for unrelated source
  settings; Migrate uses that explicit extraction and requires full-document
  preservation for the target, including target-only servers outside its
  reference subset. A literal comparison match is therefore not migration
  approval. The targeted comparison/convert/migrate tests exercise these
  differences with synthetic values. Retain the separate entry policies
  unless a future refactor demonstrably preserves each contract.
- **Workflow vs Agents vs Router vs Orchestrator:** these are layered
  responsibilities rather than evidence of duplicate implementation.
  Audit revalidation and common approval/document schemas before refactoring.
- **Memory vs Context vs Semantic vs Token Pack:** measure actual retrieval
  benefit and byte/token budgets. Optional dependencies must remain lazy and
  no private content should leave the trusted local environment by default.
- **Quality Gate and Dashboard:** relatively large source modules, but the
  former validates evidence and the latter renders it. A concrete duplicated
  artifact input path was identified: Dashboard independently opened bounded
  JSON files and repeated strict parsing while Quality Gate already had a
  guarded snapshot reader. Dashboard now reuses the established reader and
  parser, preserving its report shapes and separate presentation responsibility.
  Consider further decomposition only when a real duplicated responsibility
  is identified.

The existence of a repeated private helper name (for example `_digest` or
`_path`) is **not sufficient justification** for extracting another public
module. Errors, allowed inputs, file semantics and security boundaries may
differ. A verified reduction in duplication should remove behavior or code
without expanding the outward-facing API.

The guarded snapshot implementation now lives in dependency-free Core and
is shared by Scanner, Doctor, Risk, and the Quality Gate adapter. Existing
Gate callers retain their error contract; scanner selection and `SIZE`/`READ`
diagnostics remain separate from the artifact policy. This rejects linked
regular-file leaves and detected replacement or mutation without reading
from them into analysis; it is not a filesystem sandbox.

One verified refactor now shares the existing strict JSON parse policy across
the scanner, converter, comparer, Risk and Quality Gate. Risk now uses the
same bounded parser helper after its existing JSONC normalization rather than
repeating the depth/duplicate-key/nonstandard-constant policy. It still parses
the guarded snapshot and retains its own mapping, coverage and reporting rules.
Byte limits, secret checks,
JSONC normalization, client-specific validation and error reporting remain
with each caller. This removes repeated parser plumbing without introducing
a public command, a new module, or an external dependency.

A further shared Core stream now supplies discovery/read coverage for both
Scanner and Doctor. Doctor's opt-in `--require-coverage` combines diagnosis
and that coverage in one traversal; its existing default report remains
unchanged. Risk shares guarded discovery and reads, but its coverage has a
separate meaning: it must also assess each recognized MCP server mapping.
Do not replace Risk's semantic coverage with Scanner's read coverage.

The following synthetic local checks were reproduced with the launcher on a
supported MCP JSON file and the three source entry points. No external server
or configured command was accessed.

| Input | Scanner `--require-coverage` | Doctor `--require-coverage` | Risk default coverage |
| --- | --- | --- | --- |
| Valid configuration plus a linked directory | Incomplete, exit 2 | Incomplete, exit 2 | Incomplete, exit 2 |
| Readable JSON with a non-object server entry | Read coverage complete, structural error, exit 1 | Read coverage complete, structural error, exit 1 | Mapping coverage incomplete, exit 2 |

A successful read is not a successful diagnosis or security assessment. A
cross-tool regression in `tests/test_configward_risk.py` preserves that
second distinction even when Risk's severity threshold is disabled. This
evidence supports retaining the Risk coverage policy rather than adding
another common flag or merging the reports.

Heal's candidate review now projects the shared Risk report from the exact
in-memory snapshot rather than independently reconstructing mapping coverage.
The compact projection avoids allocating per-server finding records that a
copy preview does not display.
The original copy-preview contract is preserved: incomplete mappings retain
only credential-pattern codes, block the copy, and never yield an approval.
The standalone Risk report can show findings from the entries it assessed
before reporting incomplete coverage. Eight local synthetic scenario reports
and exit codes remained byte-identical across this refactor, including the
approval digest for the ready candidates. Neither tool executes configured
commands or writes a copy during preview.

## Consolidation acceptance gates

1. **User value first:** demonstrate one realistic task end-to-end before
   proposing a new public command. Collect an explicit before/after result.
2. **Compatibility:** retain the supported filenames, `configward` scanner
   invocation, all fifteen command names and their exit/output contracts.
   Version the replacement before relocating import paths or adding aliases.
3. **Security:** keep local-only defaults, explicit approvals, refusal of
   unsupported formats and independent validation of auth/transport.
4. **Evidence:** run focused regressions and full cross-platform CI, including
   the 52-case synthetic rule corpus. Record exactly what passed, skipped or
   was not measured. Benchmarks of synthetic fixtures are not comparative
   evaluations of actual agents.
5. **Maintenance:** prefer changes to existing modules. Introduce a new
   module only when its responsibility and benefit are independently
   justified; otherwise use the current component guide or a narrowly scoped
   function.
6. **Presentation:** the README teaches the Core task first; the complete
   technical inventory belongs here. Keep `AGENTS.md` and `HANDOFF.md` as
   transparent developer continuity files, not user-facing advertising.

## Next bounded audits (no unverified deletion)

- **Core usability:** a [local synthetic paired pilot](../bench/core-ux-01/README.md)
  on the 0.5.0 GitHub release compared three CLI invocations (scan, compare,
  preview) with the direct migration preview. Twenty identical preview
  reports, unchanged originals, preserved target-only settings and exit-2
  refusal of an unsupported selected option support the direct route for
  this explicit migration goal. It does not replace separate diagnosis or
  review-only tasks, or measure human or agent performance. Continue with
  independent first-run feedback and separately evaluate other Core goals.
- **Read/copy interface duplication:** compare Doctor/Heal and
  Convert/Migrate outputs for consistent safety messages and explicit
  approval requirements; do not unify their write authority.
- **Optional layer relevance:** a [synthetic Workflow exercise](../bench/workflow-practical-01/README.md)
  completed four tasks via 20 explicit record invocations. An early dependent
  record was rejected; reopening the changed source preserved the independent
  task and invalidated two transitive dependents. It required 27 CLI invocations
  in total, so retain Workflow as an optional evidence layer rather than
  requiring it for simple Core tasks. It is not content-change detection or
  independent validation. Benchmark actual user completion time, errors and
  unnecessary tool calls with and without the Skill using independent matched
  observations, and evaluate Labs separately.
- **Package layout:** consider future `src/` implementation boundaries with
  thin compatibility shims only after import and CLI consumers are mapped.
  This first pass deliberately does **not** move existing modules.

The target is **fewer decisions and clearer evidence for users**, not a
cosmetic reduction in module count or concealment of development tooling.
