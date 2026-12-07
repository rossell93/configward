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

## Check a candidate wheel before installing

Use the same reviewed source to compare a local wheel before creating a new
environment. Obtain its expected SHA-256 from the reviewed build or artifact
record, not by accepting an untrusted download's self-reported digest:

~~~sh
python -I -B scripts/check_engine.py --wheel rossellforge_configward-0.5.0-py3-none-any.whl --sha256 EXPECTED_64_HEX_DIGITS
~~~

Replace `EXPECTED_64_HEX_DIGITS` with the actual reviewed digest. The two
options are required together and are mutually exclusive with
`--site-packages`. The checker reads at most 16,000,000 archive bytes, rejects
links, and checks that full archive digest before parsing the same in-memory
snapshot. It supports the current pure-Python `py3-none-any` wheel layout,
with at most 128 regular stored/deflated entries and a 1,000,000-byte limit
per member. Duplicate or case-colliding names, unsafe paths, encrypted entries,
and unsupported or corrupt archives fail closed.

The declared engine files are decompressed and compared with the source.
Expected distribution metadata names are allowed; required metadata includes
`METADATA`, `WHEEL`, `RECORD` and `entry_points.txt`. Missing required names
are invalid input. For an otherwise exact candidate, the checker additionally
verifies every archive member against its unique SHA-256 and size row in
`RECORD` (the row for `RECORD` itself has empty hash and size), checks the
distribution name/version and pure-Python wheel tags, and compares console
entry points with the reviewed `pyproject.toml`. These are consistency checks,
not authentication or complete metadata validation.
Other member names (including `.pth` and alternate `.data` installation paths)
are reported as extras and prevent an exact result, even if the core payload
fingerprints agree. No archive member is extracted or executed. The JSON
report adds `mode: wheel`, `archive_sha256`, `record_verified` and
`entry_points_verified`. The last two are true only after successful
additional checks on an otherwise exact candidate; drift/incomplete payloads
do not undergo those checks. The same exit meanings apply; a digest mismatch,
invalid RECORD/entry points or unreadable/unsupported archive returns exit 2.

A successful preflight establishes that the selected archive matches the
supplied digest, supported layout, reviewed engine payload and the additional
consistency checks above. It is not a
signature, full wheel validation, installability check or authorization to
run code. Supply the same independently reviewed digest to the installer.

## Stage a verified installation in one command

From the reviewed source directory, the installer can enforce the same checks
with its optional `--verify-source` flag. Supply a trusted local wheel and
its independently reviewed digest, and choose a new destination:

~~~sh
python -I -B scripts/install.py --verify-source --wheel rossellforge_configward-0.5.0-py3-none-any.whl --sha256 EXPECTED_64_HEX_DIGITS --dest .venv-reviewed --dry-run
~~~

The preview checks the candidate without creating the destination. Remove
`--dry-run` only when ready to stage the reviewed wheel. The installer takes
a bounded private copy, runs the full wheel preflight before creating the
environment, installs that exact copy offline without dependencies, and
requires the installed core fingerprint to match the preflight fingerprint
before the usual launcher checks. If installation or verification fails, the
existing cleanup applies to the newly created environment only. The previous
installation and its launcher remain untouched. Existing destinations are
refused; nothing changes which executable the host selects. The new path is
printed on success. Use a trusted and stable source and filesystem, and a
standard supported venv layout; this is not a security sandbox, full installed
metadata check, or authorization to switch environments. The existing installer
behavior is unchanged without the flag.

## If the installation differs

1. Review the report and preserve the existing environment and any local
   changes. A difference does not prove that the target is older.
2. Select a reviewed revision and a validated local wheel. Require an exact
   preflight with the independently reviewed digest. Follow the
   [offline installer guide](installation.md#install-a-local-wheel-offline)
   and create a fresh environment using `--dest`, `--wheel` and the same
   `--sha256`; do not overwrite the old one.
3. Run this comparison on the new environment. Separately verify the intended
   executable with `--version`, `--tools` and relevant synthetic smoke tests.
   Check optional dependencies separately before using advanced modules.

These are the read-only before/after comparison stages of an update workflow,
not an automatic updater or online revision resolver. The installed-directory
comparison does not verify launchers or package metadata. Neither mode verifies
actual import resolution, bytecode, optional dependencies, authenticity or general
security. It does not install or update a native agent skill. For that separate
component, see [skill installation integrity](agent-integration.md#read-only-installation-integrity-check)
and [plugin distribution](plugin-distribution.md).

## Save and resolve an explicit engine selection

Keep reviewed environments side by side. After staging and testing one, use
`select_engine.py` from a trusted source tree to preview a selection, then
save it under a new record name outside the selected environment:

~~~sh
python -I -B scripts/select_engine.py preview .venv-reviewed
python -I -B scripts/select_engine.py save .venv-reviewed reviewed.json --approve APPROVAL_SHA256
python -I -B scripts/select_engine.py resolve reviewed.json
~~~

Replace `APPROVAL_SHA256` with the digest from the preview you reviewed.
The record binds the absolute environment and launcher paths, Python minor
version, reviewed core fingerprint, launcher bytes and `pyvenv.cfg` bytes.
The save operation repeats the preview and refuses stale approvals and existing
record paths. Resolution checks the record and repeats the byte comparison;
a missing, changed or linked required file prevents successful resolution.

For an update, stage and test a separate environment and save another record.
Choose that record when resolving the launcher. To return to the previous
environment, resolve the earlier record again, with its own reviewed source.
If the selected installation belongs to a different source revision, pass
`--source /path/to/reviewed/source` before the subcommand. Keep that source
available and use the same Python minor version and a supported local venv
layout. Records are local to the host and include private absolute paths;
do not publish them. The digest is a review binding, not a signature.

The resolved JSON gives a launcher path to use explicitly. This mechanism
never executes a launcher, updates a mutable global alias, modifies `PATH`,
installs packages or switches a client automatically. It does not prove that
the launcher invokes the expected interpreter, or verify dependencies,
bytecode, installed metadata or the entire environment. Use trusted stable
sources, environments, records and directory ancestors. This is not a
race-resistant filesystem sandbox or permission to run untrusted code.
