# Install the ConfigWard CLI

Use a dedicated Python environment on Windows, macOS or Linux. Start with Python 3.11 or newer and support for `venv` and `ensurepip`. The [published GitHub wheel](#install-the-051a1-github-pre-release) needs no source checkout. The source installer requires a checkout or unpacked source distribution containing `scripts/install.py`.

The CLI is optional for the standalone [ConfigWard skill](agent-integration.md).
Installing the skill or the [skills-only plugin](plugin-distribution.md) does
not install the Python package.

## Versions and recorded release status

This checkout uses **0.5.1a2 (alpha candidate)**. The installation instructions below remain pinned to the earlier verified release until matching 0.5.1a2 release artifacts are published and verified. The [0.5.1a1 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a1) was published from revision `2afe2daef0c495e841d74c9eb3fea589765366dd`; later development checkouts may differ even when their version strings match. It includes fifteen unified commands
and the advanced modules listed in the [tool reference](tools.md). The
repository's documented release history records [0.4.0 on PyPI](https://pypi.org/project/rossellforge-configward/0.4.0/)
and its [publication run](https://github.com/rossell93/configward/actions/runs/47582668535).
The [0.5.0 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.0) was published separately from PyPI, from revision `668305bde20df25ba392555bcbe2c54d8a4145c4`. Consult the current
[GitHub releases](https://github.com/rossell93/configward/releases) and [PyPI
release history](https://pypi.org/project/rossellforge-configward/#history)
independently. See the [changelog](../CHANGELOG.md) for feature history.

Use a reviewed checkout or its validated CI wheel to try the prepared code.
Record the Git revision or artifact digest: a version string alone does not
identify every change in a development checkout. Experimental agent features
remain supervised; the documented competitive study has no live results.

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

You can also install a reviewed checkout into your selected environment with
`python -m pip install .`. Install `.[skills]` for advanced YAML validation;
other optional dependencies and their purposes are listed in the
[tool reference](tools.md#advanced-modules-in-the-prepared-050-distribution).
No package installation is needed to run `python configward.py .` from a
checkout. See the [scanner quick start](tools.md#scanner-quick-start) for a
synthetic first run and report formats.

## Install a published package

To install the package available through [PyPI](https://pypi.org/project/rossellforge-configward/)
in your selected Python environment:

~~~sh
python -m pip install rossellforge-configward
configward --version
configward .
~~~

An unpinned command selects the version available at installation time. It does
not select the development checkout. Once 0.5.0 is listed on PyPI, pin it with
`python -m pip install rossellforge-configward==0.5.0` and use
`python -m pip install "rossellforge-configward[skills]==0.5.0"` for the optional
skills extra. Until then use the [GitHub pre-release wheel](#install-the-051a1-github-pre-release), the recorded 0.4.0 release or a reviewed source installation. To pin 0.4.0 explicitly:

~~~sh
python -m pip install rossellforge-configward==0.4.0
~~~

For that release's optional skills extra, use
`python -m pip install "rossellforge-configward[skills]==0.4.0"`.
Check `configward --version` and `configward --tools` before using examples:
the prepared compare, migrate, orchestrate and assist commands are not in 0.4.0.
The project remains experimental. Maintainers should use the separate
[publishing guide](../PUBLISHING.md) for release instructions.

## Install the 0.5.1a1 GitHub pre-release

Download `rossellforge_configward-0.5.1a1-py3-none-any.whl` from the official
[v0.5.1a1 pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a1) into a **new, empty working directory**.
This is the published alpha artifact, not the current development checkout.
Its recorded SHA-256 is:

~~~text
ba72dfd1e607d68e68c1eed477b22292848acfca7566fa3044c1c0aed00c13a8
~~~

Verify the downloaded wheel against this digest before installing; stop on
a mismatch. This checks expected bytes, not a signature or authorship. The
Core CLI can install from that local wheel using bundled pip without a package
index. Optional integrations require additional reviewed dependencies and are
not installed with `--no-deps`.

### macOS or Linux

In that directory, using a supported Python interpreter:

~~~sh
python3 -c 'import hashlib,pathlib,sys; p=pathlib.Path("rossellforge_configward-0.5.1a1-py3-none-any.whl"); sys.exit(0 if hashlib.sha256(p.read_bytes()).hexdigest()=="ba72dfd1e607d68e68c1eed477b22292848acfca7566fa3044c1c0aed00c13a8" else "Wheel digest mismatch")' && \
python3 -m venv .venv && \
./.venv/bin/python -m pip install --no-index --no-deps --no-cache-dir ./rossellforge_configward-0.5.1a1-py3-none-any.whl
~~~

Only proceed if installation succeeded:

~~~sh
./.venv/bin/configward --version
./.venv/bin/configward --tools
mkdir synthetic
printf '%s\n' '{"mcpServers":{"demo":{"command":"demo-server","args":["--stdio"]}}}' > synthetic/.mcp.json
./.venv/bin/configward synthetic --require-coverage --json
~~~

### Windows PowerShell

Use Python 3.12 as an example. This block stops if verification or setup
fails; it creates a dedicated environment without changing execution policy.

~~~powershell
& {
    $wheel = ".\rossellforge_configward-0.5.1a1-py3-none-any.whl"
    if ((Get-FileHash -ErrorAction Stop -Algorithm SHA256 $wheel).Hash -ne "ba72dfd1e607d68e68c1eed477b22292848acfca7566fa3044c1c0aed00c13a8") {
        throw "Wheel digest mismatch"
    }
    py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Environment creation failed" }
    & .\.venv\Scripts\python.exe -m pip install --no-index --no-deps --no-cache-dir $wheel
    if ($LASTEXITCODE -ne 0) { throw "Installation failed" }
}
~~~

Only proceed if installation succeeded:

~~~powershell
& .\.venv\Scripts\configward.exe --version
& .\.venv\Scripts\configward.exe --tools
New-Item -ItemType Directory -Path synthetic
'{"mcpServers":{"demo":{"command":"demo-server","args":["--stdio"]}}}' | Set-Content -Encoding utf8 synthetic\.mcp.json
& .\.venv\Scripts\configward.exe synthetic --require-coverage --json
~~~

Expect version `0.5.1a1`, the fifteen unified tools, and a synthetic scan with
one file checked/read, complete coverage and no findings. The placeholder
server is not launched. This procedure was reproduced with the exact published
wheel in a fresh Linux environment; Windows/macOS instructions use their
native paths, and no separate manual install observation is claimed there.
Keep existing working environments intact; choose a different directory
for subsequent releases.

## Install the 0.5.0 GitHub pre-release

The earlier [v0.5.0 release](https://github.com/rossell93/configward/releases/tag/v0.5.0) remains available. To reproduce it, download `rossellforge_configward-0.5.0-py3-none-any.whl` into a separate empty directory and follow the same [offline procedure](#install-the-051a1-github-pre-release), replacing the wheel filename and expected version with 0.5.0 and using this exact historical SHA-256:

~~~text
f29f1d755c2d9e22f34e62ba300268249e3cc87f66ea38203d0712f5a50e80a7
~~~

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
