# Package ConfigWard as a plugin

ConfigWard has a portable Agent Plugins manifest at [`plugin.json`](../plugin.json).
The plugin package is **0.1.1** and contains the existing **0.3.0**
skill. These versions are separate from the optional **0.5.0** CLI. The plugin
contains instructions, references and branding; it does not bundle an MCP
server, lifecycle hooks, the CLI, credentials or a package installer.

A package on GitHub or a successful local installation is not a public
ChatGPT directory listing. Public publication requires a verified developer
identity, the required organization permissions, automated checks, review and
a separate publishing step. ConfigWard has not established that public listing.

## Build a reviewable ZIP

From a reviewed checkout, select a new filename in an existing output
directory. Python 3.11 or later is sufficient; no third-party package or
network connection is required. Preview without writing, then create the ZIP:

~~~sh
python scripts/package_plugin.py --output /existing/output/configward-plugin-0.1.1.zip
python scripts/package_plugin.py --output /existing/output/configward-plugin-0.1.1.zip --apply
~~~

Quote paths containing spaces. On Windows, use an appropriate path such as
`C:/work/output/configward-plugin-0.1.1.zip`. The command refuses an existing
destination rather than replacing it. The JSON report includes archive size,
SHA-256 and the paths and hashes of its seven entries:

~~~text
plugin.json
docs/logo.svg
skills/configward/LICENSE.txt
skills/configward/SKILL.md
skills/configward/agents/openai.yaml
skills/configward/references/commands.md
skills/configward/references/development.md
~~~

The packager reads a fixed file list, not the entire repository. Additional
files and local settings are excluded. It checks the package's identity and
the supported local icon references; it is not OpenAI's submission validator.
Keep the manifest and resources in the reviewed checkout. A report's hash
binds the output bytes; it does not attest publisher identity or safety.

To make the same inputs reproducible across Git checkouts, packaging converts
CRLF line endings to LF in the seven UTF-8 resources. It uses sorted entry
names, fixed ZIP timestamps and file permissions, and stored entries without
compression. It does not change the source files. This is separate from the
project skill installer's byte-for-byte copy behavior.

The GitHub Actions Tests workflow builds the ZIP and retains it with its JSON
report in the `configward-plugin-package` artifact. Select the workflow run
for the exact reviewed commit. These are CI artifacts, not directory releases.

## Verify an existing ZIP offline

From the reviewed checkout that should have produced the package, run:

~~~sh
python scripts/package_plugin.py --check /existing/output/configward-plugin-0.1.1.zip
~~~

The verifier reconstructs the deterministic reference ZIP in memory and
compares its complete bytes with the selected file. It reports both SHA-256
hashes and byte counts. It never interprets or extracts the candidate archive,
installs a plugin, overwrites files, or contacts a network service.

| Exit | Meaning |
| --- | --- |
| 0 | Exact bytes match the reference ZIP |
| 1 | Complete candidate bytes differ from the reference |
| 2 | Invalid input or incomplete verification |

An archive with equivalent contents but different ZIP metadata, compression
or trailing data does not match. The reference uses the same CRLF-to-LF
normalization as the builder. Both the candidate and reference are limited to
512,000 bytes. Missing, linked or nonregular candidates and inaccessible or
invalid source inputs are refused. Do not combine `--check` with `--output`
nor `--apply`.

An exact match proves agreement with the selected reviewed checkout, not
publisher identity, safety, native client discovery or directory approval.
Use trusted local paths that are not being modified concurrently.

## Inspect and test before submitting

Inspect the ZIP entries, manifest, complete skill and its references. Extract
the archive into a new trusted directory using an archive tool. The extracted
directory is the plugin root, with `plugin.json` directly inside it; there is
no additional outer folder in the ZIP.

For supported Codex clients, follow the official local marketplace flow to
make that directory available, then install it through the client's plugin
controls. Verify its displayed identity, included skill and behavior in a
fresh session. For ChatGPT, use the upload and testing flow available to your
account. A client reading the manifest does not prove that the skill was used
or that the task succeeded. Avoid loading a separate standalone copy of the
same ConfigWard skill during a controlled plugin test.

Plugin hosts can namespace included skills. Codex's native catalog reports
this plugin's skill as `configward:configward`; the standalone installation
continues to use `configward`. Check the client's skill selector rather than
assuming that these are interchangeable installation identifiers.

Use the [standalone skill installation guide](agent-integration.md) when a
plugin host is unavailable. The CLI remains optional and must be installed
and checked separately before attributing diagnostic results to it.

## Public directory submission

The listing links the published [privacy policy](https://rossell93.github.io/configward/privacy.html)
and [support channel](https://github.com/rossell93/configward/issues). Review the
policy against the actual package and support practices before submitting.
OpenAI's privacy-policy requirement also applies to skills-only plugins;
an optional metadata field is not an exemption from the guidelines. Verify
that the linked page is publicly reachable before uploading the ZIP.

The intended publishing flow is:

1. Review the exact built archive and choose the owning organization/project
   and verified developer identity in the OpenAI developer dashboard.
2. Upload the ZIP to create a draft. Review the imported listing and resolve
   the platform's validation findings.
3. Test the installed package in supported clients and submit it for review.
4. After approval, publish it explicitly and verify its public listing.

`developerName` identifies the project's intended brand, RossellForge; it does
not establish a verified publisher identity. The directory uses the verified
identity selected in the dashboard. No account, organization, country
availability or approval is invented or configured by the build script.

This package is skills-only. It does not reserve a public plugin name, submit
itself, or register a service. If a future version needs an MCP connection,
review the platform's migration requirements before choosing a submission
path; adding MCP to an existing skills-only publication is currently restricted.

Official references, reviewed 2026-12-07:
[package format](https://developers.openai.com/plugins/build/plugins),
[submission and metadata](https://developers.openai.com/plugins/deploy/submission),
[plugin guidelines](https://developers.openai.com/plugins/plugin-guidelines),
[Agent Plugins schema](https://agent-plugins.org/schemas/1.0.0/plugin.schema.json).
