# Install the ConfigWard CLI

Use a dedicated Python environment on Windows, macOS or Linux. Start with Python 3.11 or newer and support for `venv` and `ensurepip`. The [published GitHub wheel](#install-the-051a7-github-pre-release) needs no source checkout. The source installer requires a checkout or unpacked source distribution containing `scripts/install.py`.

The CLI is optional for the standalone [ConfigWard skill](agent-integration.md).
Installing the skill or the [skills-only plugin](plugin-distribution.md) does
not install the Python package.

## Versions and recorded release status

This checkout uses **0.5.1a7 (alpha source)**. The verified [0.5.1a7 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a7) was published on 2026-12-28 from exact revision `80f2ce0ff6470f3af678dc8a7fb07d2791126858`. Its three release assets match the successful [main CI artifact](https://github.com/rossell93/configward/actions/runs/52225960399/artifacts/18021294721); the [Secure auth preview](https://github.com/rossell93/configward/actions/runs/52225960411) and [tag Tests run](https://github.com/rossell93/configward/actions/runs/52238819702) passed. This is GitHub-only, separately from PyPI. A source version alone does not identify a frozen artifact; verify the exact tag and digest before installing.

**Recommended GitHub pre-release: 0.5.1a7.** [Install and verify the exact wheel](#install-the-051a7-github-pre-release).

The earlier [0.5.1a6 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a6) was published on 2026-12-27 from exact revision `5b297890ec72dff94d5faebfdee30486d942da4c`. Its three release assets match the successful [main CI artifact](https://github.com/rossell93/configward/actions/runs/52129276661/artifacts/17984300413); the [Secure auth preview](https://github.com/rossell93/configward/actions/runs/52129276658) and [tag Tests run](https://github.com/rossell93/configward/actions/runs/52132698367) passed. This is GitHub-only, separately from PyPI. A source version alone does not identify a frozen artifact; verify the exact tag and digest before installing.

The earlier [0.5.1a5 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a5) was published on 2026-12-27 from exact revision `790cbf55abd87f3d1cbaf7ab532f7bd88151c852`. Its three release assets match the successful [main CI artifact](https://github.com/rossell93/configward/actions/runs/52078760481/artifacts/17964085279); the [Secure auth preview](https://github.com/rossell93/configward/actions/runs/52078760496) passed. This is GitHub-only, separately from PyPI. A source version alone does not identify a frozen artifact; verify the exact tag and digest before installing.

The earlier [0.5.1a4 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a4) was published on 2026-12-27 from exact revision `ee0dc65cfa304b47b5f54cd470868c8aabe55bd7`. Its three release assets match the successful [main CI artifact](https://github.com/rossell93/configward/actions/runs/52058568430/artifacts/17954668901); the [Secure auth preview](https://github.com/rossell93/configward/actions/runs/52058568492) passed. This is GitHub-only, separately from PyPI. A source version alone does not identify a frozen artifact; verify the exact tag and digest before installing.

The [0.5.1a3 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a3) was built from exact revision `e5015d10f4cce9b7d93ca757f9272f83922a3475`. Its published wheel, source distribution and SHA-256 manifest match the successful [main CI artifact](https://github.com/rossell93/configward/actions/runs/51971789069/artifacts/17920433829). The release is GitHub-only, separately from PyPI.

The earlier [0.5.1a2 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a2) was built from exact revision `a11a267e3d0dbfa3e2e262f17601c3addd0e1f38` and its published wheel and source distribution were verified against the successful [main CI artifact](https://github.com/rossell93/configward/actions/runs/51922066748/artifacts/17901816759). Later development checkouts may differ even when their version strings match. The published alpha includes fifteen unified commands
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

The Windows example selects Python 3.12. If your supported interpreter is on `PATH` as `python`, use `python scripts/install.py` on any of the three platforms. Choose an existing parent directory that you can write to. The installer creates the environment at its final location and prints the executable's absolute path after verification. You can use it immediately without activating a shell environment. On terminals that cannot represent a Unicode path, the installer displays escaped characters and a UTF-8 notice instead of reporting a successful installation as failed. Use a UTF-8 console to recover the literal launcher path; do not copy the escaped spelling as a shell command.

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

An unpinned command selects the version available at installation time, not
the development checkout or GitHub-only alpha. Check the actual PyPI listing
independently. To try the verified 0.5.1a7 alpha use the
[GitHub pre-release wheel](#install-the-051a7-github-pre-release). To pin the
recorded 0.4.0 PyPI release explicitly:

~~~sh
python -m pip install rossellforge-configward==0.4.0
~~~

For that release's optional skills extra, use
`python -m pip install "rossellforge-configward[skills]==0.4.0"`.
Check `configward --version` and `configward --tools` before using examples:
the prepared compare, migrate, orchestrate and assist commands are not in 0.4.0.
The project remains experimental. Maintainers should use the separate
[publishing guide](../PUBLISHING.md) for release instructions.

## Install the 0.5.1a7 GitHub pre-release

Download `rossellforge_configward-0.5.1a7-py3-none-any.whl` from the official
[v0.5.1a7 pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a7) into a **new, empty working directory**.
This is the published alpha artifact, not the current development checkout.
Compare the downloaded file with the release’s `SHA256SUMS.txt` and the
recorded wheel SHA-256:

~~~text
3b3937d45397ee5b969ac5fce6c2cc0eced704273cb83fbc815cd0f136134b27
~~~

Verify the downloaded wheel against this digest before installing; stop on
a mismatch. This checks expected bytes, not a signature or authorship. The
Core CLI can install from that local wheel using bundled pip without a package
index. Optional integrations require additional reviewed dependencies and are
not installed with `--no-deps`.

### macOS or Linux

In that directory, using a supported Python interpreter:

~~~sh
python3 -c 'import hashlib,pathlib,sys; p=pathlib.Path("rossellforge_configward-0.5.1a7-py3-none-any.whl"); sys.exit(0 if hashlib.sha256(p.read_bytes()).hexdigest()=="3b3937d45397ee5b969ac5fce6c2cc0eced704273cb83fbc815cd0f136134b27" else "Wheel digest mismatch")' && \
python3 -m venv .venv && \
./.venv/bin/python -m pip install --no-index --no-deps --no-cache-dir ./rossellforge_configward-0.5.1a7-py3-none-any.whl
~~~

Only proceed if installation succeeded:

~~~sh
./.venv/bin/configward --version
./.venv/bin/configward --tools
mkdir synthetic
printf '%s\n' '{"mcpServers":{"demo":{"command":"demo-server","args":["--stdio"]}}}' > synthetic/.mcp.json
./.venv/bin/configward synthetic --require-coverage --json
./.venv/bin/configward-doctor synthetic --require-coverage --json
~~~

### Windows PowerShell

Use Python 3.12 as an example. This block stops if verification or setup
fails; it creates a dedicated environment without changing execution policy.

~~~powershell
& {
    $wheel = ".\rossellforge_configward-0.5.1a7-py3-none-any.whl"
    if ((Get-FileHash -ErrorAction Stop -Algorithm SHA256 $wheel).Hash -ne "3b3937d45397ee5b969ac5fce6c2cc0eced704273cb83fbc815cd0f136134b27") {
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
& .\.venv\Scripts\configward-doctor.exe synthetic --require-coverage --json
~~~

Expect version `0.5.1a7`, the fifteen unified tools, and a synthetic scan with
one file checked/read, complete coverage and no findings. Doctor reports the
same complete read coverage while explaining diagnostics in one pass. The placeholder
server is not launched. The exact published wheel was installed offline in a fresh
Linux environment; its fifteen help commands and the matching portable fixture
(2 files checked/read, no findings, and no Doctor diagnostics) passed. Both
exclusive synthetic editor-fragment conversions also produced the expected
portable mappings without changing their inputs. The
[CI package job](https://github.com/rossell93/configward/actions/runs/52225960399/job/161502510503)
also verified installed synthetic workflows and Scanner coverage. Windows/macOS
instructions use native paths; no separate manual install observation is claimed there.
Keep existing working environments intact; choose a different directory
for subsequent releases.

## Install the 0.5.1a6 GitHub pre-release

Download `rossellforge_configward-0.5.1a6-py3-none-any.whl` from the official
[v0.5.1a6 pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a6) into a **new, empty working directory**.
This is the published alpha artifact, not the current development checkout.
Compare the downloaded file with the release’s `SHA256SUMS.txt` and the
recorded wheel SHA-256:

~~~text
691fbeeb3f67d90361591ee99fa94cc747f680d7ee7811390d95a3040c4dab41
~~~

Verify the downloaded wheel against this digest before installing; stop on
a mismatch. This checks expected bytes, not a signature or authorship. The
Core CLI can install from that local wheel using bundled pip without a package
index. Optional integrations require additional reviewed dependencies and are
not installed with `--no-deps`.

### macOS or Linux

In that directory, using a supported Python interpreter:

~~~sh
python3 -c 'import hashlib,pathlib,sys; p=pathlib.Path("rossellforge_configward-0.5.1a6-py3-none-any.whl"); sys.exit(0 if hashlib.sha256(p.read_bytes()).hexdigest()=="691fbeeb3f67d90361591ee99fa94cc747f680d7ee7811390d95a3040c4dab41" else "Wheel digest mismatch")' && \
python3 -m venv .venv && \
./.venv/bin/python -m pip install --no-index --no-deps --no-cache-dir ./rossellforge_configward-0.5.1a6-py3-none-any.whl
~~~

Only proceed if installation succeeded:

~~~sh
./.venv/bin/configward --version
./.venv/bin/configward --tools
mkdir synthetic
printf '%s\n' '{"mcpServers":{"demo":{"command":"demo-server","args":["--stdio"]}}}' > synthetic/.mcp.json
./.venv/bin/configward synthetic --require-coverage --json
./.venv/bin/configward-doctor synthetic --require-coverage --json
~~~

### Windows PowerShell

Use Python 3.12 as an example. This block stops if verification or setup
fails; it creates a dedicated environment without changing execution policy.

~~~powershell
& {
    $wheel = ".\rossellforge_configward-0.5.1a6-py3-none-any.whl"
    if ((Get-FileHash -ErrorAction Stop -Algorithm SHA256 $wheel).Hash -ne "691fbeeb3f67d90361591ee99fa94cc747f680d7ee7811390d95a3040c4dab41") {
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
& .\.venv\Scripts\configward-doctor.exe synthetic --require-coverage --json
~~~

Expect version `0.5.1a6`, the fifteen unified tools, and a synthetic scan with
one file checked/read, complete coverage and no findings. Doctor reports the
same complete read coverage while explaining diagnostics in one pass. The placeholder
server is not launched. The exact published wheel was installed offline in a fresh
Linux environment; its fifteen help commands and the matching portable fixture
(2 files checked/read, no findings, and no Doctor diagnostics) passed. The
[CI package job](https://github.com/rossell93/configward/actions/runs/52129276661/job/161192036156)
also verified installed synthetic workflows and Scanner coverage. Windows/macOS
instructions use native paths; no separate manual install observation is claimed there.
Keep existing working environments intact; choose a different directory
for subsequent releases.

## Install the 0.5.1a5 GitHub pre-release

Download `rossellforge_configward-0.5.1a5-py3-none-any.whl` from the official
[v0.5.1a5 pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a5) into a **new, empty working directory**.
This is the published alpha artifact, not the current development checkout.
Compare the downloaded file with the release’s `SHA256SUMS.txt` and the
recorded wheel SHA-256:

~~~text
1f5b85148240d31e73285fc5940ab70218bbeb5aa7e6bf57e5d77bc4d42f1409
~~~

Verify the downloaded wheel against this digest before installing; stop on
a mismatch. This checks expected bytes, not a signature or authorship. The
Core CLI can install from that local wheel using bundled pip without a package
index. Optional integrations require additional reviewed dependencies and are
not installed with `--no-deps`.

### macOS or Linux

In that directory, using a supported Python interpreter:

~~~sh
python3 -c 'import hashlib,pathlib,sys; p=pathlib.Path("rossellforge_configward-0.5.1a5-py3-none-any.whl"); sys.exit(0 if hashlib.sha256(p.read_bytes()).hexdigest()=="1f5b85148240d31e73285fc5940ab70218bbeb5aa7e6bf57e5d77bc4d42f1409" else "Wheel digest mismatch")' && \
python3 -m venv .venv && \
./.venv/bin/python -m pip install --no-index --no-deps --no-cache-dir ./rossellforge_configward-0.5.1a5-py3-none-any.whl
~~~

Only proceed if installation succeeded:

~~~sh
./.venv/bin/configward --version
./.venv/bin/configward --tools
mkdir synthetic
printf '%s\n' '{"mcpServers":{"demo":{"command":"demo-server","args":["--stdio"]}}}' > synthetic/.mcp.json
./.venv/bin/configward synthetic --require-coverage --json
./.venv/bin/configward-doctor synthetic --require-coverage --json
~~~

### Windows PowerShell

Use Python 3.12 as an example. This block stops if verification or setup
fails; it creates a dedicated environment without changing execution policy.

~~~powershell
& {
    $wheel = ".\rossellforge_configward-0.5.1a5-py3-none-any.whl"
    if ((Get-FileHash -ErrorAction Stop -Algorithm SHA256 $wheel).Hash -ne "1f5b85148240d31e73285fc5940ab70218bbeb5aa7e6bf57e5d77bc4d42f1409") {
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
& .\.venv\Scripts\configward-doctor.exe synthetic --require-coverage --json
~~~

Expect version `0.5.1a5`, the fifteen unified tools, and a synthetic scan with
one file checked/read, complete coverage and no findings. Doctor reports the
same complete read coverage while explaining diagnostics in one pass. The placeholder
server is not launched. The offline wheel installation, version, tool list and synthetic coverage
checks were reproduced with the exact artifact in a fresh Linux environment; Windows/macOS instructions use their
native paths, and no separate manual install observation is claimed there.
Keep existing working environments intact; choose a different directory
for subsequent releases.

## Install the 0.5.1a4 GitHub pre-release

Download `rossellforge_configward-0.5.1a4-py3-none-any.whl` from the official
[v0.5.1a4 pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a4) into a **new, empty working directory**.
This is the published alpha artifact, not the current development checkout.
Compare the downloaded file with the release’s `SHA256SUMS.txt` and the
recorded wheel SHA-256:

~~~text
d703b714027d6c2371f28a8590417e5b73575ac22005fa28b79077c40e60c5c6
~~~

Verify the downloaded wheel against this digest before installing; stop on
a mismatch. This checks expected bytes, not a signature or authorship. The
Core CLI can install from that local wheel using bundled pip without a package
index. Optional integrations require additional reviewed dependencies and are
not installed with `--no-deps`.

### macOS or Linux

In that directory, using a supported Python interpreter:

~~~sh
python3 -c 'import hashlib,pathlib,sys; p=pathlib.Path("rossellforge_configward-0.5.1a4-py3-none-any.whl"); sys.exit(0 if hashlib.sha256(p.read_bytes()).hexdigest()=="d703b714027d6c2371f28a8590417e5b73575ac22005fa28b79077c40e60c5c6" else "Wheel digest mismatch")' && \
python3 -m venv .venv && \
./.venv/bin/python -m pip install --no-index --no-deps --no-cache-dir ./rossellforge_configward-0.5.1a4-py3-none-any.whl
~~~

Only proceed if installation succeeded:

~~~sh
./.venv/bin/configward --version
./.venv/bin/configward --tools
mkdir synthetic
printf '%s\n' '{"mcpServers":{"demo":{"command":"demo-server","args":["--stdio"]}}}' > synthetic/.mcp.json
./.venv/bin/configward synthetic --require-coverage --json
./.venv/bin/configward-doctor synthetic --require-coverage --json
~~~

### Windows PowerShell

Use Python 3.12 as an example. This block stops if verification or setup
fails; it creates a dedicated environment without changing execution policy.

~~~powershell
& {
    $wheel = ".\rossellforge_configward-0.5.1a4-py3-none-any.whl"
    if ((Get-FileHash -ErrorAction Stop -Algorithm SHA256 $wheel).Hash -ne "d703b714027d6c2371f28a8590417e5b73575ac22005fa28b79077c40e60c5c6") {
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
& .\.venv\Scripts\configward-doctor.exe synthetic --require-coverage --json
~~~

Expect version `0.5.1a4`, the fifteen unified tools, and a synthetic scan with
one file checked/read, complete coverage and no findings. Doctor reports the
same complete read coverage while explaining diagnostics in one pass. The placeholder
server is not launched. The offline wheel installation, version, tool list and synthetic coverage
checks were reproduced with the exact artifact in a fresh Linux environment; Windows/macOS instructions use their
native paths, and no separate manual install observation is claimed there.
Keep existing working environments intact; choose a different directory
for subsequent releases.

## Install the 0.5.1a3 GitHub pre-release

Download `rossellforge_configward-0.5.1a3-py3-none-any.whl` from the official
[v0.5.1a3 pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a3) into a **new, empty working directory**.
This is the published alpha artifact, not the current development checkout.
Compare the downloaded file with the release’s `SHA256SUMS.txt` and the
recorded wheel SHA-256:

~~~text
bab0f893ca0ccb24178a39f422f1bf11313b5d71a5363b7fbcdbb078a8ae0f2a
~~~

Verify the downloaded wheel against this digest before installing; stop on
a mismatch. This checks expected bytes, not a signature or authorship. The
Core CLI can install from that local wheel using bundled pip without a package
index. Optional integrations require additional reviewed dependencies and are
not installed with `--no-deps`.

### macOS or Linux

In that directory, using a supported Python interpreter:

~~~sh
python3 -c 'import hashlib,pathlib,sys; p=pathlib.Path("rossellforge_configward-0.5.1a3-py3-none-any.whl"); sys.exit(0 if hashlib.sha256(p.read_bytes()).hexdigest()=="bab0f893ca0ccb24178a39f422f1bf11313b5d71a5363b7fbcdbb078a8ae0f2a" else "Wheel digest mismatch")' && \
python3 -m venv .venv && \
./.venv/bin/python -m pip install --no-index --no-deps --no-cache-dir ./rossellforge_configward-0.5.1a3-py3-none-any.whl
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
    $wheel = ".\rossellforge_configward-0.5.1a3-py3-none-any.whl"
    if ((Get-FileHash -ErrorAction Stop -Algorithm SHA256 $wheel).Hash -ne "bab0f893ca0ccb24178a39f422f1bf11313b5d71a5363b7fbcdbb078a8ae0f2a") {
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

Expect version `0.5.1a3`, the fifteen unified tools, and a synthetic scan with
one file checked/read, complete coverage and no findings. The placeholder
server is not launched. The offline wheel installation, version, tool list and synthetic coverage
checks were reproduced with the exact artifact in a fresh Linux environment; Windows/macOS instructions use their
native paths, and no separate manual install observation is claimed there.
Keep existing working environments intact; choose a different directory
for subsequent releases.

## Install the 0.5.1a2 GitHub pre-release

The earlier [v0.5.1a2 pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a2) remains available, built from `a11a267e3d0dbfa3e2e262f17601c3addd0e1f38`. Download `rossellforge_configward-0.5.1a2-py3-none-any.whl` into a separate empty directory. Follow the [offline procedure](#install-the-051a3-github-pre-release) above, replacing **every wheel filename, expected version and digest** with the 0.5.1a2 values here:

~~~text
54ac73616ca2b2fa33de59fb0a70153c536cce3f2fee402e0677b87c7ce1ed72
~~~

Do not use the 0.5.1a3 digest for this earlier wheel.

## Install the 0.5.1a1 GitHub pre-release

The earlier [v0.5.1a1 pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a1) remains available, built from `2afe2daef0c495e841d74c9eb3fea589765366dd`. To reproduce it, download `rossellforge_configward-0.5.1a1-py3-none-any.whl` into a separate empty directory. Follow the [offline procedure](#install-the-051a3-github-pre-release) above, replacing **every wheel filename, expected version and digest** in the commands with the 0.5.1a1 values here:

~~~text
ba72dfd1e607d68e68c1eed477b22292848acfca7566fa3044c1c0aed00c13a8
~~~

Do not use the 0.5.1a3 digest for this earlier wheel.

## Install the 0.5.0 GitHub pre-release

The earlier [v0.5.0 release](https://github.com/rossell93/configward/releases/tag/v0.5.0) remains available. To reproduce it, download `rossellforge_configward-0.5.0-py3-none-any.whl` into a separate empty directory and follow the same [offline procedure](#install-the-051a3-github-pre-release), replacing the wheel filename and expected version with 0.5.0 and using this exact historical SHA-256:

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
