# ConfigWard Risk (development preview)

Risk is a static, local review of selected MCP configuration settings. It
complements the syntax scanner and Doctor. It never executes a configured
command, resolves DNS, connects to a server, installs a package, or modifies
a configuration file. This is not a full security audit.

~~~sh
configward-risk .
configward-risk .mcp.json --json
configward-risk . --fail-on medium
configward-risk --list-rules
~~~

Use the verified [0.5.1a7 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a7)
wheel or install a reviewed development checkout with `python -m pip install .`.
The published PyPI v0.3.0 distribution does not yet include this command.

## Coverage and rule scope

The report uses the same bounded file discovery and snapshot reads as
ConfigWard. It recognizes selected strict JSON, VS Code JSONC and Codex
TOML MCP mappings, and reports existing credential-pattern findings in
supported instruction files. It also examines configured but disabled
servers: a finding is not evidence that a command has run.

For a custom review fragment in the published 0.5.1a7 GitHub alpha or
reviewed development source, choose one [explicit input kind](tools.md#review-a-new-configuration-fragment-by-explicit-input-kind):

~~~sh
configward-risk codex-mcp-preview.toml --input-kind codex-toml --json
~~~

The selected file uses the same bounded snapshot and rules; no new
discovery, network access or write occurs. Valid Codex TOML and Gemini JSON
may have no MCP mapping and report zero analyzed servers; strict MCP JSON
and VS Code JSONC without a recognized mapping remain incomplete. This is
not an assertion that the client configuration is complete or safe. The
option is not included in the earlier published 0.5.1a6 or recorded PyPI
0.4.0 versions and cannot be combined with rule listing.

| Severity | Review indicators |
| --- | --- |
| High | Recognized credential patterns, literal sensitive environment/header values, URL user information, simple privileged container flags |
| Medium | Non-loopback HTTP, recognized shell execution flags, simple unpinned npx/uvx package specifications, wildcard-like environment inheritance |
| Low | Dynamic executables, dynamic or unrecognized endpoints |

These are review priorities, not validated exploitability or a calibrated
security score. They can flag benign test placeholders. Environment
references matching a narrow placeholder pattern are not assumed to be safe;
they simply do not trigger the literal-value rule. HTTPS and version pins
do not establish trust. Literal loopback detection does not use DNS.
A dynamic URL suffix does not suppress the user-information finding when a
parseable literal HTTP(S) authority contains userinfo, nor the non-loopback HTTP
finding when the address and scheme are literal. A dynamic or malformed
authority still requires endpoint review; the tool never resolves variables.

Package and container checks deliberately recognize only simple invocation
forms. The container check recognizes the documented Docker `container run`
and `container create` aliases and a leading literal `--name VALUE` or
`--name=VALUE` option for Docker and Podman. Names are consumed as option
values, not flags; arguments after an image or `--` are not examined.
Unknown options, nonliteral names, wrappers, aliases and complex specifications
may still be missed. See the [Docker CLI reference](https://docs.docker.com/reference/cli/docker/container/run/)
and [Podman CLI reference](https://docs.podman.io/en/stable/markdown/podman-run.1.html).
There is no full client schema or shell parser.

The wildcard-like environment inheritance rule checks literal string list
entries. For recognized Codex TOML, it also checks the string `name` of
`env_vars` tables with a supported `source` (`local` or `remote`, defaulting
to `local` when omitted). Other table fields are not treated as inheritance
names. This is a static indicator to review client semantics, not evidence
that a wildcard expands, any environment value exists, or a credential was
accessed. Structured entries are not interpreted this way for JSON clients.

## Reports and CI

JSON reports include rule IDs, relative filenames, severity, static
recommendations, and 1-based server ordinals within each recognized map.
Matched values, executable names, endpoint strings, and server names are
not printed. Filenames can still be sensitive: review reports before sharing.

Exit codes:
- 0: complete review of supported inputs, with no findings at or above the chosen threshold.
- 1: complete review with findings at or above the threshold.
- 2: invalid arguments, no supported files, or an incomplete review due to
  unreadable directories, linked directories, omitted linked/nonregular
  supported files, unreadable/oversized files, ambiguous/invalid MCP
  mappings or non-object server entries.

The default failure threshold is high. `--fail-on none` disables the
severity gate, not the incomplete-review gate. Coverage is limited to the
supported files and rules; complete does not mean safe. Risk reports shared
local discovery omissions, without following linked directories or opening
linked/nonregular leaves. Explicitly ignored dependency directories and
unsupported filenames are outside discovery scope. Unrecognized or
unsupported client settings can still pass without findings. Run the
standard scanner separately for structural diagnostics.

## Reproducible evaluation

The [labeled synthetic corpus](../tests/risk-cases.json) includes positive
and negative examples for each MCP-specific risk rule. Run:

~~~sh
python -m unittest -v tests.test_configward_risk
~~~

The test checks exact expected rule codes (including expected absences),
redaction, incomplete input handling, exit codes, and absence of process
execution or network calls for a synthetic configuration. All examples
are placeholders. The corpus is authored for the currently supported
rules; it is not an independent benchmark, production accuracy estimate,
or comparison with Superpowers, ECC, or other security tools. Expand it
with independently reviewed fixtures and record false positives and
missed findings before making comparative claims.
