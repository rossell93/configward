# ConfigWard Dashboard (development preview)

Dashboard combines local review modules into an interactive, self-contained
HTML document or a structured JSON report. It is not a hosted service and
does not start a web server.

From a reviewed development checkout:

~~~sh
python -m pip install .
configward-dashboard . > configward-report.html
configward-dashboard . --json > configward-report.json
~~~

Open the HTML file directly in a browser. The report uses embedded styles,
native expandable detail tables, no JavaScript, no remote assets, and a
restrictive Content Security Policy. Locations containing nonprinting
characters are quoted and escaped in HTML; isolated surrogate values are
shown as visible escapes so the report remains valid UTF-8. Structured JSON
retains the original values.
Always choose a new output file. Shell redirection can overwrite files
before ConfigWard starts.

To enable advanced skill review, install the optional skills extra:

~~~sh
python -m pip install ".[skills]"
configward-dashboard . --skills --workflow workflow.json > configward-report-full.html
~~~

## Panels

- Diagnostics: errors, warnings, repair preview coordinates and guidance. The
  same Doctor inspection reports attempted files, successfully read files,
  and unassessed relative locations with omission reasons. Incomplete read
  coverage marks this panel incomplete without treating omissions as diagnostic
  findings. A successfully read malformed file can still have a syntax finding;
  the separate risk panel evaluates whether its configuration was assessable.
- MCP risk: severity, analyzed server counts and unassessed inputs.
- Context inventory: file size, approximate token proxy and duplicate
  paragraph locations. Optimize's unassessed directory omissions mark this
  panel incomplete without adding findings. Retained relative locations and
  the count of additional encountered directory omissions are shown within
  the existing row cap; use the full Optimize JSON for the complete bounded
  inventory. It does not claim measured token savings.
- Agent Skills: optional metadata and simple-link validation.
- Workflow and Agents: optional recorded phase progress and proposed role
  assignments from an explicitly chosen plan.

- Agent Runtime results (optional): imported single, sequential or parallel
  batch result status, including failed and unstarted jobs. Parallel imports
  additionally show reported wave and worker counts and validate wave order.
- Memory retrieval (optional): imported literal context or semantic search /
  context counts, without record IDs, titles or bodies.
- Token optimization (optional): imported token-pack report counts and
  budget, with payload byte-length and SHA-256 verification. Token counts
  are reported, not independently recounted.

## Explicit artifact imports (development preview)

From a stable, trusted checkout, prepare the files using the individual
commands documented in [Runtime](runtime.md), [Memory](memory.md) and
[Optimize](optimize.md). Then select them explicitly:

~~~sh
configward-dashboard . --workflow workflow.json --runtime-result runtime-result.json --memory-result memory-context.json --token-report token-report.json > dashboard.html
~~~

Each import is optional; the existing default behavior is preserved. Use
complete result JSON, not a Runtime preview or token payload-only export.
Selected artifacts are limited to 512,000 bytes each. The dashboard uses
the same stable, bounded file snapshot reader and strict JSON parser as the
existing Core tools. It rejects nonregular or linked leaf files, changed-file
races, ambiguous duplicate JSON keys, inconsistent counts, invalid result
statuses and token payload digest mismatches. It
summarizes the supported fields without opening the Memory database, calling
an agent, loading a tokenizer or running an embedding model. Reported counts
and statuses are not independently verified evidence, an authenticity check
or a measurement of current provider usage. The separate files need not
belong to the same workflow snapshot. No automatic workflow advancement or
context injection occurs. A stopped runtime batch or invalid requested
artifact marks the report incomplete while preserving other panels.

Counts are separate because findings can overlap between modules. No
aggregate security score is produced. Each panel distinguishes completed
supported checks from incomplete, unavailable, not applicable or
unrequested analysis. A completed review is not proof of safety.
Displayed details are capped at 100 rows per panel; exact summary counts
and omitted-row counts are retained. Individual commands provide full
detail. Reviews run sequentially and can observe different snapshots of
a changing checkout; run against a stable trusted directory.

## Privacy and exit status

The dashboard uses local analyzers and does not execute configured commands,
access the network, start agents, open the Memory database or output the
contents of instruction files, workflow evidence, imported memory records or
model responses. Explicit artifact imports necessarily read the selected
local files into memory. It does include
relative filenames, task IDs and role labels, so review the report before
sharing it. It is not a security sandbox. Never scan an untrusted
filesystem or publish reports containing private identifiers.

Exit 0: a report was generated without an incomplete requested review.
Exit 1: the optional strict gate detected findings.
Exit 2: invalid input, an unavailable requested review, or incomplete
coverage. A report can still be emitted with exit 2. Workflow progress
is descriptive rather than an independent test-verification gate.

The published v0.4.0 distribution includes the original dashboard, not these
new artifact panels or disclosure controls.
