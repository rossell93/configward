# Changelog

## Unreleased

- Report Optimize's omitted linked/reparse directories and supported instruction-named directories as incomplete context coverage, with bounded relative details and a count for additional encountered omissions in CLI and Dashboard.

- Make Dashboard Diagnostics use Doctor's one-pass read coverage, reporting attempted/read counts and relative unassessed inputs without counting omissions as diagnostic findings or changing strict exit semantics.

## 0.5.1a7 — alpha (GitHub only)

Published and verified on 2026-12-28 from exact revision
`80f2ce0ff6470f3af678dc8a7fb07d2791126858`. See the [GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a7)
and its exact [main CI artifact](https://github.com/rossell93/configward/actions/runs/52225960399/artifacts/18021294721). All 15 Tests jobs and the separate security contract passed before and after the preparation PR; the [tag Tests run](https://github.com/rossell93/configward/actions/runs/52238819702) also passed. PyPI 0.4.0 remains independently available. These changes are selected static checks and supervised local workflows, not proof of client runtime compatibility or model superiority.

### Safer local selection and review

- Exclude discovered Windows reparse-point directories in legacy and coverage-aware Scanner/Doctor/Risk discovery, and reject explicitly selected linked or reparse-point roots before resolution. Preserve report schemas and the trusted-directory boundary (#210).
- Let Scanner, Doctor and Risk explicitly select an existing parser for one custom-named review fragment via `--input-kind`, without broadening directory discovery, read limits, report schemas, or separate Heal/Migrate write scope (#214).
- Accept an explicit `input_kind` for Assist's read-only review goal, selecting one custom-named configuration fragment with the same guarded parser selection as Scanner, Doctor and Risk. Preserve the existing request/report defaults and separate repair/migration copy scope (#218).
- Reject explicit Windows UNC and device namespace selections in standalone Compare and default-stdout Convert before selected path access. Check both Compare operands before either read, preserve existing exclusive-output behavior and local-file results, and do not claim a broader filesystem sandbox (#221).

### Diagnostic precision

- Use physical LF, CRLF and CR line boundaries for JSON/JSONC syntax diagnostics and Doctor/Heal comma repair coordinates, including mixed newlines and Unicode code-point columns. Candidate bytes and LF/CRLF approvals remain unchanged; changed coordinates require a fresh approval (#211).
- Flag wildcard-like environment inheritance names in supported Codex TOML `env_vars` tables in Risk, Assist and local MCP review. Preserve literal-string checks and report only redacted review indicators, not inferred expansion or environment values (#212).
- Locate raw credential findings on physical LF, CRLF and CR source lines, including Unicode separators inside text, with one finding per physical line and consistent Doctor, Risk and SARIF coordinates. Preserve the existing credential heuristic and decoded-marker policy (#215).
- Locate recognized decoded credential markers in valid JSON and JSONC string values and keys on their physical source lines, including when other lines already have raw findings. Deduplicate raw and decoded findings per line, retain raw ordering and redaction, and preserve the existing TOML aggregate and conversion/comparison screening policies (#216).
- Locate selected JSON/JSONC server entry diagnostics on their direct root-map key's physical source line in Scanner, Doctor and SARIF, sharing the existing physical-line index and escaped-token decoding. Match browser/extension entry locations without changing rule counts, order, severity, redaction or TOML/root-level locations (#223).

### Portable conversion and migration review

- Add opt-in `convert --output NEW_FILE` for exclusive, bounded UTF-8 review fragments, avoiding shell-redirection truncation. Preserve default stdout, existing originals and destination names, and the separate Heal/Migrate approval contracts (#213).
- Accept explicit VS Code editor JSONC as a source-only mode for conservative Claude/Codex review fragments, requiring a server-only root and explicit supported transports. Refuse editor settings and credential patterns instead of stripping them, preserve the original converter output and exclusive new-file contract, and do not claim native Copilot migration (#219).
- Document and test a synthetic editor-fragment review pipeline from a source checkout, and include its fixture in the verified source distribution without modifying the existing portable pair (#220).
- Flag selected literal transport, command, argument and URL declaration changes between shared servers in the read-only editor-managed VS Code to native Copilot browser migration preflight. Mark unsupported or nonliteral pairs unassessed, keep existing policy flags and credential blocking, and never expose server names or values or claim runtime equivalence (#222).

### Regression evidence

- Add a test-only contract for malformed TOML: Scanner/Doctor preserve complete read coverage while Risk requires assessed mapping coverage. No runtime policy change (#217).
- Keep the original 15 scanner fixtures and the 52-case benchmark corpus intact; add a separate shared JSON/JSONC coordinate fixture and require its inclusion in the source distribution (#223).

## 0.5.1a6 — alpha (GitHub only)

Published and verified on 2026-12-27 from exact revision
`5b297890ec72dff94d5faebfdee30486d942da4c`. See the [GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a6)
and its exact [main CI artifact](https://github.com/rossell93/configward/actions/runs/52129276661/artifacts/17984300413). All 15 Tests jobs and the separate security contract passed before and after the merge; the [tag Tests run](https://github.com/rossell93/configward/actions/runs/52132698367) also passed. PyPI 0.4.0 remains independently available.

- Explain safe alternatives for unsupported Assist copy requests without reading the selected files or falling back to another tool (#202).

- Expose the next supervised copy step in Assist for repair and migration previews without changing native reports, approval digests, or exit codes (#201).

- Reuse the read-only migration destination observation in Heal without changing either approval or exclusive export contract (#200).

- Report occupied or uncheckable migration destinations during read-only preview without changing approval digests, exclusive export, or verification (#199).

- Document a portable Windows PowerShell Assist quickstart with an explicitly encoded request and read-only examples (#203).
- Reject explicit Windows UNC and device namespace paths in Assist before local advisory input I/O (#204).
- Locate MCP server-specific findings on their corresponding source lines in the browser checker and VS Code extension (#205).
- Align the public optional CLI installation guide with the published, digest-pinned 0.5.1a5 GitHub wheel (#206).
- Report all matching decoded credential lines in the browser checker and VS Code extension while deduplicating raw and decoded matches and preserving physical line numbers across LF, CRLF and CR (#207).

## 0.5.1a5 — alpha (GitHub only)

Published and verified on 2026-12-27 from exact revision
`790cbf55abd87f3d1cbaf7ab532f7bd88151c852`. See the [GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a5)
and its exact [main CI artifact](https://github.com/rossell93/configward/actions/runs/52078760481/artifacts/17964085279). All 15 Tests jobs and the separate security contract passed before and after the merge. PyPI 0.4.0 remains independently available.

- Refresh the verified offline install guide and continuity handoff without changing historical assets (#192, #194).
- Diagnose missing or unsupported MCP Python SDK versions with a same-interpreter command, without automatic installation or credential disclosure (#193).
- Preserve installer status on legacy console encodings, including paths the output encoding cannot represent; file contents, install location and integrity checks are unchanged (#195).
- Prepare reviewed migration copies from fresh Codex TOML files without an existing MCP table, retaining unrelated settings, exact approval binding, and strict standalone comparison and credential checks (#196).
- Align the package verification version with the candidate (#197).

## 0.5.1a4 — alpha (GitHub only)

Published and verified on 2026-12-27 from exact revision
`ee0dc65cfa304b47b5f54cd470868c8aabe55bd7`. See the
[GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a4)
and its exact [main CI artifact](https://github.com/rossell93/configward/actions/runs/52058568430/artifacts/17954668901).
PyPI and independently versioned skill/plugin and extension packages remain unchanged.

- Explain supervised copy preview and verification; provide Doctor's opt-in read coverage in the same pass, clarify distinct Core coverage contracts, and link to separately authorized Heal previews (#176–#181).
- Reuse the static Risk review in Heal without changing repair or copy authority (#180).
- Recognize named privileged container invocations and statically known remote HTTP/userinfo risks when only an endpoint suffix is dynamic (#182, #185, #186).
- Check supported Codex environment inheritance shapes and redact cyclic repair parent-path errors (#183, #184).
- Check VS Code MCP sandbox option types consistently in the Python scanner, browser checker and extension source; these shape checks do not certify enforcement (#187, #188).
- Screen recognized decoded credential markers in excluded comparison and extraction fields (#189).
- Preserve human diagnostics in legacy console encodings, including paths outside the encoding's character set, without changing JSON or SARIF (#190).

## 0.5.1a3 — alpha (GitHub only)

Published and verified on 2026-12-26 from exact revision
`e5015d10f4cce9b7d93ca757f9272f83922a3475`. See the
[GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a3)
for the verified wheel, source distribution and SHA-256 manifest. The
[main CI artifact](https://github.com/rossell93/configward/actions/runs/51971789069/artifacts/17920433829)
provided these exact distributions. PyPI publication was unchanged.

- Explain explicit input, read coverage, comparison scope and field-policy boundaries with synthetic Core checks (#164).
- Document a reproducible direct repair-preview pilot without claiming independent agent performance or authorizing application (#165).
- Share the strict JSON parser in static Risk review and preserve explicit tool names in CLI help and errors (#167, #168).
- Turn root path-resolution and cyclic parent-path failures into safe argument or migration errors without echoing paths (#169, #170).
- Validate documented Codex MCP boolean/tool-list options and environment/header connection field types locally; report field names, never supplied keys or values. Do not resolve credentials, run helpers, or automatically repair these options (#172, #173).
- Strengthen packaging CI with the pinned artifact uploader and bounded unit-test steps without eliminating checks (#163, #171).

## 0.5.1a2 — alpha (GitHub only)

Published on 2026-12-26 from verified revision
`a11a267e3d0dbfa3e2e262f17601c3addd0e1f38`. See the
[GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a2)
for the exact Python artifacts and their checksums. Later main changes are
not included in that release; PyPI publication was unchanged.

- Make empty or unsupported-only human-readable Scanner and Doctor checks explicitly unassessed without changing legacy exit codes or structured output (#151, #152).
- Preserve Scanner text/SARIF and Dashboard HTML output for unusual paths, including nonprinting characters and undecodable POSIX filename bytes (#156, #157).
- Detect recognizable credential markers after valid JSON/JSONC/TOML string decoding in the local Scanner and browser checker; this is a limited heuristic, not a guarantee of secret-free configuration (#159).
- Add local-in-tab read-only Copilot MCP migration boundary and public fixed-remote Agent Plugins authentication preflights. The browser tools do not resolve credentials, contact servers, convert configurations or establish runtime compatibility or approval (#153–155, #158).
- Document the exact published 0.5.1a1 offline installation, scanner discovery and first-run coverage checks; exercise complete and incomplete coverage and comparison match/drift with synthetic examples (#150, #160).
- Bound the optional CI dependency installation step to 20 minutes without bypassing failures or changing the test matrix (#161).

## 0.5.1a1 — alpha candidate (GitHub only)

- Add opt-in Quality Gate v3 policy for explicitly selected input byte bindings; reject stale, missing or invalid configurations independently of unchanged revision and test artifacts. Preserve v1/v2 policy and manifest contracts.

- Reuse the complete validated portable conversion and private Codex renderer during migration rather than re-parsing each changed server. Preserve candidate bytes, full-document verification, final comparison and approval binding; regressions measure deterministic work reduction.

- Share one guarded trailing-comma candidate and character-coordinate helper across Doctor and Self-Healing. Reject malformed or duplicate internal offsets before offering a repair, preserving valid BOM/CRLF/Unicode reports, exact candidate bytes and approval-bound new-copy policy.

- Record a reproducible migration preview workflow using one invocation rather than three; the frozen local pilot observed identical preview reports, not an independent agent benchmark (#142).
- Document the exact digest-pinned 0.5.0 GitHub wheel and offline installation smoke test (#146).
- Add a reproducible four-task Workflow exercise covering dependency blocking and explicit evidence reopening (#147).
- Verify the installed input-bound v3 gate against actual CI JUnit evidence; changed or missing bound bytes block the gate (#148).

## 0.5.0 — alpha

### Additional source history at the 0.5.0 release tag

- Prepare the skill 1.0.0 promotion and portable plugin 0.2.0, with workflow content unchanged from the reviewed RC1. Record RC1 CI, host discovery and representative local acceptance evidence, including the two final local permission/missing-input exercises. Finalize only after the promoted package and revision pass verification. No independent agent comparison or public publication is claimed.

- Prepare skill 1.0.0-rc.1 and portable plugin 0.1.9: consolidate repeated workflow, mode, tool, evidence and recovery instructions into a compact entry point with conditional references and a unified set of acceptance scenarios. Preserve mandatory host checks, exact output and authorization boundaries, existing optional CLI commands and the five-resource install contract. This is a release candidate, not a claim of stable or independently measured agent performance.

- Prepare skill 0.9.0 and portable plugin 0.1.8 with Adaptive Intelligence: evidence-triggered escalation and de-escalation, optional reference loading for substantial work, targeted rechecks, budget-aware choices and explicit stop conditions. Preserve mandatory host checks, the five-resource install contract and the optional CLI. No model-setting changes, automatic cost savings or comparative agent-quality results are claimed.

- Prepare skill 0.8.0 and portable plugin 0.1.7 with Learning & Recovery: reconcile current task state, distinguish unknown outcomes from failures, resume only unresolved work, use evidence-guided retries and scoped lessons, and document the existing explicit verified JSON repair history route. Preserve the five-resource skill contract and optional CLI. No automatic memory collection, retry, model training or new engine capability is provided.

- Prepare skill 0.7.0 and portable plugin 0.1.6 with Artifact Quality Control: explicit acceptance criteria, inspection of final exported files, measured versus visual evidence, pass/fail/not-checked decisions, targeted rechecks after edits, and format-specific checks for documents, data, print, media and archives. Preserve the existing five-resource bundle and CLI. This is a workflow, not an embedded artifact validator or measured improvement in agent quality.

- Prepare skill 0.6.0 and portable plugin 0.1.5 with Intelligent Tool Selection: capability and authorization checks, exact output and source preservation, context-aware tool discovery, purposeful fallback and uncertain-write reconciliation. Keep the existing five-resource bundle and CLI unchanged. These are reusable assistant instructions, not a new executable router or measured improvement in agent quality.

- Prepare standalone skill 0.5.0 and portable plugin 0.1.4 with Universal Workflow: direct, structured and reinforced modes, domain-specific acceptance checks, capability-aware tool selection, and honest partial completion. Retain the five-resource install contract and existing development/CLI routes. The skill supplies instructions, not new artifact tools or demonstrated improvements in model quality.

- Prepare standalone skill 0.4.0 and portable skills-only plugin 0.1.2. Connect the existing optional skill recommendation, evidence diagnosis, batch recovery and context preparation commands to practical capability-checked workflows. Preserve CLI-free use, explicit approvals and the five-resource install contract. This is not a native ChatGPT installation or proof of improved agent quality.

- Fix false Quality Gate rejection of JUnit logs containing HTML doctype or entity-like text in CDATA and comments. Reject actual DTD declarations through the XML parser, including encoded declarations missed by the former text filter, while preserving original artifact digests, test outcome checks and log privacy.

- Publish a privacy policy for the skills-only plugin, link it from the site and listing, and advance the plugin package to 0.1.1. Clarify host/tool processing, optional CLI use, public support and retention controls; this does not establish directory approval or publication.

- Add a portable ConfigWard plugin manifest and a deterministic, offline seven-file ZIP packager with preview, hashes and refusal to overwrite. Reuse the standalone skill and existing SVG without bundling the CLI, an MCP server or hooks. Verify the archive in CI and document the separate public-directory submission process; this does not establish a public plugin listing.

- Introduce the standalone `configward` skill 0.3.0 with a bundled development guide, optional 0.5.0 CLI reference and Codex interface metadata. Document GitHub and project-local installation, explicit invocation and migration from `configward-development`. Refuse an existing canonical or legacy installation for the selected client instead of creating duplicate skills or updating user files. The skill requires neither Superpowers nor the CLI.

- Reduce local workflow text-validation work with compiled C0/DEL checks while preserving multiline exceptions, exact text, UTF-8 limits, error precedence and preview approvals. Add six contract regressions and a reproducible [paired local measurement](bench/workflow-text-01/README.md).

- Make the installed development skill's `assist` review and comparison routes self-contained with complete request examples, absolute-path rules and result semantics. Bump the skill to 0.2.1; the CLI remains 0.5.0.

- Avoid repeatedly serializing already selected memory records during exact-byte context export. Preserve whole-record selection, ordering, fresh reads and identical ASCII JSON/LF output; add budget and work regressions plus a reproducible [local measurement](bench/memory-context-01/README.md).

- Preserve literal Unicode line separators in Codex JSONL agent messages, including streams with LF or CRLF record endings. Add regression coverage without provider calls.

- Allow portable MCP migration when unrelated TOML values contain `nan`, `+nan` or `-nan`, while retaining full-document value checks and preserving those settings.

### Core and experimental modules

- Share guarded file snapshots between Core and Quality Gate. Scanner, Doctor and Risk refuse linked or detected unstable selected files; this is not an OS sandbox.
- Add opt-in `--require-coverage` reporting in text, JSON and SARIF, with exit 2 for incomplete coverage. Preserve legacy scanner semantics; include discovery omissions in Risk's completeness check. A complete scan is not a security certification.
- Exercise the installed coverage contract and digest-pinned offline wheel installer in the package smoke tests. The standalone optional AI API example remains preview-only by default and separate from Runtime; no provider was activated.
- Add a reproducible browser checker and converter walkthrough with synthetic input and limited-check results. Refine public documentation and discovery without changing the engine or claiming independent competitive benchmark results.

- Prepare the 0.5.0 distribution with all fifteen unified CLI tools and the advanced Python modules. Keep PyPI publication manual and explicitly gated. Align the release dry run with installed MCP, runtime, tokenizer, orchestration, repair and benchmark validation; include reproducible benchmark fixtures in the source archive. No live competitive benchmark results or general superiority claims.

- Prepare a fixed competitive study design for baseline Codex, ConfigWard, Superpowers and ECC, with four new tasks, balanced repeated sessions, source revision pins, explicit conditions freeze, isolated staging and replayable grading/scoring of actual retained observations. Add eight offline design and grader regression tests; no competitive sessions or superiority claims.

- Add a deterministic unified task entry point for review, reconcile, repair, advisory and quality goals. Share one initial file snapshot for combined Doctor/Risk review, select comparison or migration preview by explicit scope, and never invoke agents, export copies or reseal evidence. Preserve native reports and approvals; add 16 regression tests and installed-package checks.

- Reduce redundant workflow validation in Router and advisory batch/orchestrator previews by sharing freshly computed planning state only within each operation. Preserve exact Runtime requests and approval digests, per-job file/executable checks, and fresh execution preflight. Add deterministic work-count and output-equivalence regressions.

- Add an explicit Intelligent Orchestrator that links Workflow, Router, optional verified task context and sequential/parallel Runtime preview and approval. Measure actual context bytes, block incomplete routes without execution, bind exact prompts and reuse the existing Runtime approval. Add 15 regression tests including an actual locally trained tokenizer; no live provider calls or autonomous implementation.

- Add a verified portable Claude-to-Codex migration preview and exclusive-copy export with exact approval binding, full TOML preservation checks, reference comparison, and static validation. Share the existing staged publication helper with Self-Healing. Add 15 regression tests and replay the unchanged first pilot migration grader on a deterministic candidate; no claim of improved live-agent speed.

- Add a read-only cross-client MCP comparator prompted by the first paired maintenance pilot: detect missing/extra servers and differences in supported literal fields, preserve incomplete coverage for unsupported options, and report only server names and field categories. Expose both unified and standalone commands with regression and installed-package checks.

- Add a cross-platform installer for the core CLI. It creates a dedicated Python environment from the checkout or an offline local wheel, supports optional SHA-256 verification, and checks the installed CLI before printing its path.

- Add project-scoped history for verified strict JSON repairs. The learning command combines a fresh repair preview with counts of distinct verified inputs of the same configuration kind.

- Add dependency-free supervised Self-Healing for strict JSON trailing commas with exact-byte candidate checks, complete finding-free static risk review, source/destination-bound approval, atomic publication of a verified new copy and independent byte verification. Add 17 regression tests and installed-package CI validation; no original overwrite, arbitrary code repair, command execution or external model calls.

- Add dependency-free parallel advisory Runtime batches with two to four explicitly approved workers, preflight revalidation of each wave, per-job approval, stop-between-waves failure handling, ordered results and redacted Dashboard integration. Add 11 regression tests including real concurrent synthetic subprocesses in separate working directories; no provider calls or OS sandbox claims.

- Add task-bound Context Intelligence with lexical and optional local semantic rank fusion, mandatory records, opt-in exact deduplication, and exact context byte and complete advisory prompt token budgets. Revalidate reviewed artifacts on extraction and reject stale recognized context bindings in Runtime. Add 15 regression tests and installed local-tokenizer validation without provider calls.

- Add dependency-free adaptive advisory routing with explicit provider profiles, phase/risk/complexity/context constraints, shared estimated cost and requested timeout budgets, deterministic maximum-coverage allocation, and explainable rejection reasons. Include 14 regression tests and installed-package verification without model calls.

- Add a dependency-free, revision-bound Quality Gate for explicit JUnit test evidence, with SHA-256 consistency, per-check pass and skip thresholds, optional workflow completion, and fail-closed exit codes. Include 15 regression tests and an installed-package check using real pytest JUnit output; evidence authenticity and CI enforcement remain external.

- Add dependency-free scoring for frozen, paired development-agent studies, including explicit trial coverage, quality outcomes, measured resource differences and missing-data handling. Include synthetic regression tests and an installed-package CI check; independent execution remains external.

- Extend the local dashboard with native expandable detail tables and explicit redacted summaries of Runtime, Memory retrieval and token-pack results. Validate imported counts, statuses and payload integrity without executing agents or loading models.

- Add optional local tokenizer-based packing of explicit literal and semantic Memory context, with mandatory records, whole-record selection in source order, exact serialized payload token counts and SHA-256 digests, without rewriting stored content.
- Preserve the dependency-free optimizer and add synthetic budget contracts plus actual local tokenizer validation in installed-package CI. Counts exclude provider framing, tool schemas and billing.

- Add optional local embedding retrieval over explicit Memory records, using a reviewed Sentence Transformers model, bounded overlapping chunks, cosine ranking, metadata-only search and whole-record context export with an exact byte budget.
- Preserve the local store schema and core dependency-free commands. Add synthetic encoder regression tests for privacy, fresh retrieval, filtering, score validation and installed packaging; no model downloads in public CI.

- Add a bounded sequential runtime batch for up to four explicit Codex or Claude advisory jobs, with one digest binding the ordered requests, preflight validation, per-job approval rechecks and stop-on-error without automatic retries or workflow changes.
- Add synthetic regression tests for provider ordering, distinct ready tasks, invalid approval, changed context, partial results and installed package coverage.

- Add an explicit Claude Code advisory adapter with bare mode, disabled tools, strict empty MCP configuration, single-turn result validation and provider-bound approval; retain the existing Codex invocation syntax.
- Reject known credential patterns in the complete task prompt before invoking either provider, and add synthetic regression tests for provider isolation and Claude result handling.

- Add an explicit single-task Codex CLI advisory runtime with preview-bound approval, bounded subprocess capture and structured event validation; never automatically advance workflow evidence.
- Test real local synthetic subprocesses, timeout and overflow handling, and mocked agent results without paid model calls.

- Add an optional SDK v2 stdio MCP server with five read-only tools, fixed project scope, bounded single-file snapshots and structured diagnostic results.
- Refuse unsupported and linked paths, cap output details, and test actual SDK tool discovery and stdio round trips without enabling agent execution or source writes.

- Add a first-party cross-client development skill for the released 0.4.0 CLI, project-scoped preview/apply installer, and integration tests. Refresh release documentation.

## 0.4.0 — alpha

- Add a unified explicit module launcher while preserving standalone commands and scanner arguments.
- Verify all eleven installed tools using synthetic end-to-end smoke tests; include regression fixtures in the source distribution and test the unpacked archive.
- Prepare manual PyPI release validation for 0.4.0 and update the independently versioned extension package to 0.1.1.

- Add a reproducible 52-case synthetic benchmark with corpus digests, exact-match and coverage metrics, micro precision/recall/F1, per-rule counts and local timing.
- Score normalized external predictions without executing external tools; reject missing, duplicate and stale results and package the corpus with the CLI.

- Add a self-contained local HTML and JSON dashboard integrating diagnostics, MCP risk, context inventory, optional skills review and explicit workflow/agent progress.
- Escape report content, distinguish incomplete coverage, cap displayed rows, and preserve separate module metrics; add integration and privacy regression tests.

- Add deterministic role-based task coordination, bounded assignment matching, explicit handoff packets, and snapshot-bound batch result intake over Workflow.
- Reject stale and duplicate result tickets; distinguish pending capacity, missing roles and blocked dependencies. Add coordination regression tests and installed-command checks without launching agents.

- Add a deterministic development workflow planner with test-first and standard profiles, dependency gates, ordered user-attested evidence, next-phase guidance, and explicit reopening of dependent tasks.
- Detect stale plan definitions, validate bounded JSON, and keep plan updates as non-destructive output; add workflow regression and installed-command checks.

- Add an explicit per-project SQLite memory store, with bounded local records, literal search, replace/forget operations and budgeted context export.
- Keep all memory writes outside the project and document privacy limits; test project isolation, explicit persistence, read-only retrieval, resource limits and refusal of unsafe store paths.

- Add a dependency-free context inventory, configurable byte budgets, rough token sizing, and review-only exact paragraph duplicate detection across agent instructions.
- Report bounded review coverage, non-overlapping duplicate-byte metrics and redacted source locations; add regression tests for scope, limits, and no-write behavior.

- Add optional advanced Agent Skills validation with bounded YAML node parsing, metadata and naming rules, simple relative-link review, duplicate-name warnings and redacted reports.
- Add optional-dependency CI coverage and regression tests; preserve dependency-free core commands.

- Add a read-only MCP risk review command with 11 static rules, redacted reports, explicit incomplete-review handling, and severity-based CI exit codes.
- Add a labeled synthetic risk corpus and regression tests; document the limits of heuristic risk assessment and comparative evaluation.

- Add Doctor, an offline diagnostic catalog covering all core rule IDs, structured reports, and preview-only trailing-comma repair plans validated against the same snapshot.
- Refactor scanning to reuse bounded snapshots without changing the existing audit API; add regression tests for rule coverage, repair coordinates, redaction and no-write behavior.

- Support direct inspection of one supported file, report JSON syntax lines in CLI/SARIF, and accept JSONC comments and trailing commas for editor-managed `.vscode/mcp.json` only.
- Share duplicate-key detection and optional MCP mapping handling between browser checker and VS Code extension; test equivalent parser cases in Python and JavaScript.

- Add SKILL.md whitespace regression tests and an MCP compatibility guide (contributions by @rishikeshgmahajan, #4 and #5).
- Add tested synthetic MCP examples and update installation, feedback and release documentation.

## 0.3.0 — alpha

- Add an experimental VS Code extension, local diagnostics, unit and mocked editor API tests, and CI-generated installable VSIX.

- Add a browser-only MCP conversion playground with explicit limited TOML support, duplicate JSON key rejection, and 14 automated tests.

- Add a conservative bidirectional Claude Code/Codex MCP converter and regression tests.

- Add a reusable GitHub Action with workspace-scoped scanning and cross-platform smoke tests (#6).
- Reject duplicate JSON keys, nonstandard constants and excessively nested input in the Python CLI.
- Detect conflicting MCP server maps and invalid transport values in the CLI and browser checker.
- Add regression tests for ambiguous configurations.

- Transfer repository ownership to `rossell93` and update project links and publishing instructions. Existing release tags and published distributions are unchanged.

- Add a static, limited strict-JSON playground and automated checks of its core logic.
- Document the v0.2.0 features and local playground setup.

## 0.2.0 — alpha

- Recognize `.gemini/settings.json` and `mcp-config.json`.
- Check MCP argument types, mapping shapes and ambiguous transport selection.
- Export SARIF 2.1.0 findings with `--sarif`.
- Add eight unit tests (18 total).

## 0.1.0 — alpha

- Initial local configuration linting CLI, JSON output, strict mode and tests.
