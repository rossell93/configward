# Contributing to ConfigWard

Thanks for helping improve ConfigWard! Beginners and experienced contributors are welcome.

## Start here

1. Search existing issues before opening a new one.
2. Describe the affected client, Python version, expected result and actual result.
3. Use a minimal synthetic configuration; never include private files, credentials or customer data.
4. Fork the repository, create a focused branch, and open a pull request describing the change.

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

Add a regression test for new checks or bug fixes. Keep the tool read-only and dependency-light. Do not execute discovered commands or print matched secret values. Explain any compatibility limitations. Avoid unrelated formatting changes.

Security vulnerabilities should follow [SECURITY.md](SECURITY.md). Contributions are licensed under MIT.
