# A reproducible ConfigWard browser demonstration

[Open the live MCP JSON playground](https://rossell93.github.io/configward/#playground)
· [Open the converter](https://rossell93.github.io/configward/#converter)

![Illustration of the observed findings before and after a manual correction](configward-demo.svg)

The image illustrates results actually observed in the public browser playground
on 2026-12-25 UTC, then reproduced using the checker and converter source from
commit [`f00d3ff`](https://github.com/rossell93/configward/commit/f00d3ff8133c705b4e6869f36cad25c74bf84196).
It is a diagram of the recorded results, not a screenshot or claim of
automatic repair. The browser tools cover a conservative subset, not the
full Python CLI or all MCP client semantics. All inputs below are synthetic.

## 1. Find problems in a configuration

Open the playground, leave **Allow editor JSONC** off, select **Load example**
and then **Run checks**. The built-in input is:

```json
{
  "mcpServers": {
    "local": {
      "command": "example-tool",
      "args": ["--demo"]
    },
    "incomplete": {
      "args": [42],
      "env": []
    }
  }
}
```

Observed output:

```text
2 error(s) / 1 warning(s)

WARNING TRANSPORT — No recognized command or URL.

ERROR ARGS — MCP args must be an array of strings.

ERROR MAPPING — MCP env must be an object.
```

The incomplete server lacks a command or URL; the argument is a number
rather than a string; and the environment field is an array rather than
an object. The first is a warning in the checker, and the other two are errors.

These are the historical observed results. In the current checker source,
per-server structural findings also identify the physical line of the server
entry key, without including its name or configuration values in the report.
The rule codes, messages and severities are unchanged.
Recognizable literal and decoded credential markers in current JSON checker
reports are listed once per affected physical line, without their values;
decoded markers are reported only after a valid full parse. This remains a
limited heuristic, not a complete secret audit.

## 2. Review and recheck a manual correction

For this **synthetic example** only, replace the incomplete server's object
with a placeholder command, string argument and object-valued environment.
Do not infer a real command from this example.

```json
{
  "mcpServers": {
    "local": {
      "command": "example-tool",
      "args": ["--demo"]
    },
    "incomplete": {
      "command": "example-tool",
      "args": ["42"],
      "env": {}
    }
  }
}
```

Choose **Run checks** again. Observed output:

```text
0 error(s) / 0 warning(s)

No issues found by these limited checks.
```

No command or MCP server was launched. A clean static report does **not**
guarantee that a server works, is trusted, or is safe. The checker did not
automatically fix or apply a configuration.

## 3. Preview a portable conversion

In the [converter](https://rossell93.github.io/configward/#converter), choose
**Claude Code JSON → Codex TOML**, then **Load example** and **Convert**.

Observed source fragment:

```json
{
  "mcpServers": {
    "demo": {
      "type": "stdio",
      "command": "demo-server",
      "args": ["--example"]
    },
    "remote": {
      "type": "http",
      "url": "https://example.invalid/mcp"
    }
  }
}
```

Observed converted fragment:

```toml
[mcp_servers.demo]
command = "demo-server"
args = ["--example"]

[mcp_servers.remote]
url = "https://example.invalid/mcp"
```

The output is a preview, not a complete replacement for existing
configuration. Review all commands and permissions before use. The
example.invalid endpoint is a synthetic placeholder, not a live service.

## Reproducibility and boundaries

The three observations were reproduced by executing the public
[`checker.js`](checker.js) and [`converter.js`](converter.js) source from
the exact revision above in Node.js with only synthetic inputs. The checker
returned findings with codes `TRANSPORT`, `ARGS`, `MAPPING` (two errors, one
warning); the corrected example returned no findings; the converted TOML
matched the observed browser output. Browser execution and source-level
replay are distinct observations.

- These demonstrations do not establish security, full client compatibility,
  model superiority, or production readiness.
- Never paste credentials or private configuration into the public demo.
- Read [conversion limitations](conversion.md) and
  [security boundaries](../SECURITY.md).
