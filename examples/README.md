# Safe first run

These two MCP fragments use a placeholder executable (`demo-server`) and a reserved example domain (`example.invalid`). They are synthetic inputs for ConfigWard only, not working server configurations. Do not copy them into an agent's active configuration or launch the placeholder command.

From a reviewed source checkout, with Python 3.11 or later, run the
scanner directly **without installing a package**:

~~~sh
python configward.py examples/portable --strict
~~~

On Windows, `py -3.12` may replace `python`. The source checkout is the
development 0.5.0 alpha; a separately installed PyPI package can have
different commands. See the [installation guide](../docs/installation.md).

Expected output:

~~~text
2 file(s) checked; 0 finding(s).
~~~

Convert either fragment without modifying the inputs:

~~~sh
python configward_convert.py --from claude --to codex examples/portable/.mcp.json
python configward_convert.py --from codex --to claude examples/portable/.codex/config.toml
~~~

The output is a configuration fragment printed to standard output. Review it before any real-world use. The tool does not launch a server or verify connectivity.

Try editing a **copy** of one fragment to give a server a numeric command or an array containing a non-string argument. Run the checker again and compare the findings. Never include a real credential in an example.

The same portable subset can be tried in the [browser converter](https://rossell93.github.io/configward/#converter). Questions and reproducible feedback are welcome in [GitHub Issues](https://github.com/rossell93/configward/issues/1).
