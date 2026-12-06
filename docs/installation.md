# Install the ConfigWard CLI

Use the same installer on Windows, macOS and Linux to put ConfigWard and its command-line tools in a dedicated Python environment. Start with Python 3.11 or newer, support for `venv` and `ensurepip`, and a checkout or unpacked source distribution containing `scripts/install.py`.

## Install from source

Open a terminal in the ConfigWard source directory. Choose the command for your Python installation.

| Platform | Install in the current directory's `.venv` | List the installed tools |
| --- | --- | --- |
| Windows PowerShell | `py -3.12 scripts/install.py` | `& .\.venv\Scripts\configward.exe --tools` |
| macOS or Linux | `python3 scripts/install.py` | `./.venv/bin/configward --tools` |

The Windows example selects Python 3.12. If your supported interpreter is on `PATH` as `python`, use `python scripts/install.py` on any of the three platforms. Choose an existing parent directory that you can write to. The installer creates the environment at its final location and prints the executable's absolute path after verification. You can use it immediately without activating a shell environment.

To see the plan first or to choose a different destination, run the following commands. Quote paths that contain spaces.

~~~sh
python scripts/install.py --dry-run --dest "ConfigWard tools"
python scripts/install.py --dest "ConfigWard tools"
~~~

The source is the checkout containing the installer, even if you run the script from another directory. Building the source may create build metadata in that checkout. The installer runs pip with its default index and ignores existing pip settings, so a configured target directory cannot redirect the installation elsewhere. If your network requires a private index or a custom certificate configured through pip, prepare a wheel there and use the offline option below.

A source installation includes the core CLI and the source-preview modules in that checkout. The checkout's version string can match a published release while its contents differ. Keep the Git revision when you need to identify the exact source.

## Install a local wheel offline

If you already have a trusted ConfigWard wheel that provides the unified CLI (`--tools`, available from version 0.4.0), pass its path to the installer. For deployments with a known artifact, also pass its SHA-256 digest from your release records. Replace the example path, filename and digest before running.

~~~sh
python scripts/install.py --wheel "downloads/rossellforge_configward-0.4.0-py3-none-any.whl" --sha256 EXPECTED_64_HEX_DIGITS --dest "ConfigWard tools"
~~~

The wheel supplies the version and features. Wheel installation uses the Python installation's bundled pip and requires no package index. SHA-256 verification is optional and checks the selected bytes against the digest you supply.

## Existing environments and troubleshooting

- **The destination already exists.** Select a new directory with `--dest`. To try a newer revision while keeping a working installation, install it alongside the first one and run its printed command.
- **Python cannot create the environment.** Check the Python version and whether that interpreter provides `venv` and `ensurepip`. On Linux, some distributions package this support separately.
- **A source build cannot obtain its build dependencies.** Use the local wheel installation with a wheel prepared on a connected machine.
- **An installation was interrupted.** If the destination exists, inspect it before reusing the path. Creating a fresh destination allows another attempt.

The installer sets up ConfigWard's core Python package. For the optional SDK, agent skill, or editor integration, see the [MCP guide](mcp-server.md), [Codex and Claude skill guide](agent-integration.md), and [VS Code guide](../vscode/README.md).
