# ConfigWard 0.5.0 tool reference

This checkout prepares the experimental 0.5.0 Python distribution. The previously published version is 0.4.0 until separate publication succeeds.
Install from a reviewed checkout with `python -m pip install ".[skills]"`.
The optional extra enables advanced YAML parsing; the core tools need only
the Python standard library. The published 0.3.0 package predates the
unified launcher.

| Tool | Standalone command | Purpose |
| --- | --- | --- |
| scan | configward | Supported file syntax and shape checks |
| doctor | configward-doctor | Guidance and review-only repair coordinates |
| convert | configward-convert | Conservative Claude Code/Codex MCP conversion |
| compare (0.5.0) | configward-compare | Read-only literal MCP comparison for Claude, Codex and VS Code |
| migrate (0.5.0) | configward-migrate | Approved verified portable Claude-to-Codex copy |
| risk | configward-risk | Heuristic static risk review |
| skills | configward-skills | Optional bounded YAML and reference validation |
| optimize | configward-optimize | Context inventory and exact duplicate review |
| memory | configward-memory | Explicit per-project local SQLite notebook |
| workflow | configward-workflow | Dependency-aware plans and evidence recording |
| agents | configward-agents | Proposed role assignments and result intake |
| orchestrate (0.5.0) | configward-orchestrate | All-or-nothing advisory routing, context and Runtime approval |
| assist (0.5.0) | configward-assist | Explicit goal-based local checks and supervised previews |
| dashboard | configward-dashboard | Static local HTML and JSON reports |
| benchmark | configward-benchmark | Labeled synthetic evaluation |

`configward --tools` lists the available modules.
Use `configward --tool NAME --help` for the module's actual options.
Arguments after NAME are forwarded unchanged and the module's exit
code is preserved. The dispatcher imports only a fixed known module;
it does not dynamically execute configured commands or arbitrary code.
Existing command names and scanner paths remain supported.

## Advanced modules in the prepared 0.5.0 distribution

Use `python -m MODULE --help` for the actual arguments. These are not
all entries in the unified launcher; the Python module interface is intentional.

| Module | Purpose | Extra |
| --- | --- | --- |
| configward_mcp | Five read-only local stdio MCP tools | mcp |
| configward_runtime | Single approved advisory provider invocation | Reviewed external CLI |
| configward_runtime_batch | Bounded sequential advisory calls | Reviewed external CLI |
| configward_runtime_parallel | Bounded parallel advisory waves | Reviewed external CLI |
| configward_router | Deterministic provider proposals | None |
| configward_semantic | Explicit local embedding retrieval | semantic, reviewed local model |
| configward_token_pack | Exact local tokenizer packing | tokens |
| configward_context | Task-bound memory and prompt preparation | tokens; semantic optionally |
| configward_quality_gate | Revision-bound test evidence evaluation | None |
| configward_heal | Approved strict JSON repair copy | None |
| configward_learning | Verified repair history | None |
| configward_agent_benchmark | Frozen paired observation scoring | None |

The optional extras can be installed from the reviewed checkout with
`python -m pip install ".[skills,mcp,tokens]"`; install the semantic extra
separately when required. Real external CLIs and reviewed local models are
not bundled. The benchmark fixtures, competitive study design, installer
and agent skill resources are supplied in the source archive; they are not
separate console entry points or automatic installations from the wheel.

## What this release does not do

No model or external agent is launched by the planner. Workflow evidence
is user-attested, not proof of actual successful tests. The converter
does not silently migrate unsupported authentication or permissions.
Memory writes require explicit commands and the database is not encrypted.
Dashboard is a static report; review its filenames before sharing.
Optimize uses a rough byte-based token proxy, not measured billing data.
Benchmark's 52 cases are internal regression examples, not proof of
superiority over other projects.

See the individual module guides in this directory for limits and privacy.
