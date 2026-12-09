# Contributing to ConfigWard

Thanks for helping improve ConfigWard! Beginners and experienced contributors are welcome.

## Start here

1. Search existing issues before opening a new one.
2. Describe the affected client, Python version, expected result and actual result.
3. Use a minimal synthetic configuration; never include private files, credentials or customer data.
4. Fork the repository, create a focused branch, and open a pull request describing the change.

See the [documentation index](docs/README.md) for the relevant component guide,
the [changelog](CHANGELOG.md) for recorded changes, and the
[roadmap and evaluation notes](docs/README.md#project-and-evaluation) for project
context. Skill, CLI, plugin and extension versions are independent.

For repository work, read [AGENTS.md](AGENTS.md), the current
[project handoff](HANDOFF.md) and the [continuity procedure](docs/continuity.md).
Treat the handoff as dated context, verify current state and coordinate shared
files before editing.

## Local checks

Use Python 3.11 or newer. From a checkout:

~~~sh
python -m pip install ".[skills]"
python -m unittest -v
configward --version
configward --tools
configward --tool benchmark run --require-exact
~~~

Python regression tests live in `tests/`, alongside the shared synthetic
fixtures and browser tests. `python -m unittest -v` discovers them from the
repository root; to run just one Python module, use for example
`python -m unittest -v tests.test_configward_risk`. For the browser suite,
run `node --test tests/checker.test.cjs tests/converter.test.cjs`.
The [documentation index](docs/README.md) explains the repository layout.

To verify the documented Core first-run commands without installing optional
packages, run `python -S -m unittest -v tests.test_examples` from the source
checkout. CI runs this check on each OS/Python matrix member **before**
installing extras. The example subprocesses use `-S` too, so no site-packages
are required for those paths. These are synthetic acceptance checks, not
independent evidence of real-user adoption or improved task completion.

The [VS Code extension guide](vscode/README.md) documents its separate checks
and package build. Report the checks actually run and any remaining limits;
do not treat a recorded workflow phase as evidence that tests executed.

Add a regression test for new checks or bug fixes. Keep analysis read-only and
dependency-light; preserve the explicit approval boundaries of write and
runtime features. Do not execute discovered commands or print matched secret
values. Explain any compatibility limitations. Avoid unrelated formatting changes.

## Keep the public surface small

ConfigWard 0.5.0 is an alpha with a deliberate three-area architecture:
[Core, Workflow and Labs](docs/architecture.md). A new module, executable,
provider adapter or user-facing option should not be the default response
to a new request. For each proposed feature, explain:

1. Which reproducible user problem is not solved by an existing tool.
2. Why extending an existing module or guide is insufficient.
3. Its expected input/output contract, failure behavior and privacy boundary.
4. The smallest acceptance test and whether real user benefit was observed.

Prefer removing redundant layers, improving error messages or simplifying a
documented path before broadening the API. Keep the fifteen existing launcher
names and public import paths compatible unless a separately reviewed migration
with deprecation shims and regression tests has been accepted. Do not equate
new commits, synthetic test counts or repository size with product improvement.
Archive experimental ideas in a tracked issue rather than shipping an unused
module. Preserve independently required checks and read/write boundaries:
Doctor/Heal and Convert/Migrate have intentionally different authority.

## CI platforms and architecture

The Tests workflow runs Python 3.11, 3.12 and 3.13 on Linux, Windows and
macOS, plus the action smoke checks and separate browser, package and
extension jobs. macOS uses the supported `macos-26-intel` x64 runner.
See [GitHub's standard runner labels](https://docs.github.com/en/actions/reference/runners/github-hosted-runners#standard-github-hosted-runners-for-public-repositories).

This changes macOS coverage from the ARM64 `macos-latest` runner to Intel.
On 2026-12-07, two attempts of the organization PR's CI could not acquire
ARM runners for Python 3.11 and action-smoke; those jobs were cancelled
without executing steps. The test commands, Python versions, thresholds and
job count are retained. Successful Intel checks do not prove Apple Silicon
compatibility. Complete native ARM validation remains a follow-up when
runner capacity permits, including those two unexecuted checks.

### CI runs for updated pull requests

When several commits are pushed to the **same pull request**, the Tests
workflow cancels its superseded in-progress or pending run and validates
the latest head. This avoids spending runner capacity on old revisions;
a cancelled run is **not** a successful test result. Require the complete
matrix to pass on the final PR head before merging.

Each `main` or tag push retains an independent run (it uses a unique
workflow run ID rather than the PR number as its concurrency key).
The 15-job matrix, test commands, Python versions, and macOS Intel runner
selection are unchanged. GitHub Actions' cancellation only applies to
superseded runs within the Tests workflow, not other workflows or PRs.

## Documentation changes

Keep the root README focused on choosing and starting the skill or optional
CLI. Add detailed behavior to the relevant guide and link it from
[docs/README.md](docs/README.md). Preserve existing guide paths and public site
URLs, including the browser demo fragments and privacy policy.

Describe development versions separately from published packages. Retain the
limits of synthetic tests and supervised agent features; do not imply improved
model performance or current publication status without supporting evidence.

Security vulnerabilities should follow [SECURITY.md](SECURITY.md). Release
instructions are in [PUBLISHING.md](PUBLISHING.md). Contributions are licensed
under MIT.
