# Check the installed ConfigWard engine

The development CLI version can stay at `0.5.0` across several different
source revisions. A version string alone does not establish that an existing
installation includes the latest reviewed improvements.

From a reviewed checkout or unpacked source distribution, compare the core
engine against the existing environment's explicit `site-packages` directory.
Use a trusted Python 3.11+ interpreter to run the checker, not an interpreter
from an environment you do not trust.

Windows (adjust the environment path as needed):

~~~sh
python -I -B scripts/check_engine.py --site-packages ".venv/Lib/site-packages"
~~~

macOS or Linux (replace `python3.13` with the environment's Python version):

~~~sh
python3 -I -B scripts/check_engine.py --site-packages ".venv/lib/python3.13/site-packages"
~~~

The reference is the source directory containing the checker. The inventory
comes from the supported setuptools layout in `pyproject.toml`: currently
27 top-level Python modules plus the two benchmark package files. The checker
reads those exact files, compares raw bytes and reports SHA-256 digests, not
source contents. Line-ending changes count as byte differences. It also
reports unexpected immediate ConfigWard-shaped module or package names and
extra benchmark package entries, excluding the benchmark `__pycache__`.
Unrelated installed packages and distribution metadata are outside the scope.

| Exit | Report status | Meaning |
| --- | --- | --- |
| 0 | `exact` | All declared files match and no scoped extra names were found |
| 1 | `drift` | A file differs or is missing, or scoped extra names exist |
| 2 | `incomplete` | Unsafe, inaccessible, oversized or unsupported input prevents a complete comparison |

A directory or reference error can produce stderr instead of a JSON report.
The combined expected and actual fingerprints hash the ordered relative paths
and their SHA-256 digests. The actual fingerprint is null if any covered file
is missing or invalid. Equal fingerprints do not override the extra-name
check. They identify covered payload bytes, not a version order, a Git commit
or the complete environment. Changes limited to tests or documentation do not
necessarily change these fingerprints.

The check does not import the inspected modules, run launchers or invoke a
package installer. It downloads, installs, deletes and modifies nothing. It
refuses linked selected directories, linked required resources and linked
benchmark package directories (including Windows reparse points). The source
inventory is limited to 64 modules, reads to 1,000,000 bytes per file and each
immediate directory inventory to 8,192 entries. Extra entries are never opened
or traversed. Use trusted, stable directories and ancestors; this is not a
race-resistant filesystem sandbox. Extra names can still disclose information.

## If the installation differs

1. Review the report and preserve the existing environment and any local
   changes. A difference does not prove that the target is older.
2. Select a reviewed revision and a validated local wheel. Follow the
   [offline installer guide](installation.md#install-a-local-wheel-offline)
   and create a fresh environment using `--dest`; do not overwrite the old one.
3. Run this comparison on the new environment. Separately verify the intended
   executable with `--version`, `--tools` and relevant synthetic smoke tests.
   Check optional dependencies separately before using advanced modules.

This is the read-only comparison stage of an update workflow, not an automatic
updater or online revision resolver. It does not verify launchers, package
metadata, imports, bytecode, optional dependencies, authenticity or general
security. It does not install or update a native agent skill. For that separate
component, see [skill installation integrity](agent-integration.md#read-only-installation-integrity-check)
and [plugin distribution](plugin-distribution.md).
