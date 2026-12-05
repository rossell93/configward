# ConfigWard Dashboard (development preview)

Dashboard combines the existing local review modules into an inert HTML
document or a structured JSON report. It is not a hosted service and does
not start a web server.

From a reviewed development checkout:

~~~sh
python -m pip install .
configward-dashboard . > configward-report.html
configward-dashboard . --json > configward-report.json
~~~

Open the HTML file directly in a browser. The report uses embedded styles,
no JavaScript, no remote assets, and a restrictive Content Security Policy.
Always choose a new output file. Shell redirection can overwrite files
before ConfigWard starts.

To enable advanced skill review, install the optional skills extra:

~~~sh
python -m pip install ".[skills]"
configward-dashboard . --skills --workflow workflow.json > configward-report-full.html
~~~

## Panels

- Diagnostics: errors, warnings, repair preview coordinates and guidance.
- MCP risk: severity, analyzed server counts and unassessed inputs.
- Context inventory: file size, approximate token proxy and duplicate
  paragraph locations. It does not claim measured token savings.
- Agent Skills: optional metadata and simple-link validation.
- Workflow and Agents: optional recorded phase progress and proposed role
  assignments from an explicitly chosen plan.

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
access the network, start agents, read memory records or output the
contents of instruction files or workflow evidence. It does include
relative filenames, task IDs and role labels, so review the report before
sharing it. It is not a security sandbox. Never scan an untrusted
filesystem or publish reports containing private identifiers.

Exit 0: a report was generated without an incomplete requested review.
Exit 1: the optional strict gate detected findings.
Exit 2: invalid input, an unavailable requested review, or incomplete
coverage. A report can still be emitted with exit 2. Workflow progress
is descriptive rather than an independent test-verification gate.

The published v0.3.0 distribution does not yet include Dashboard.
