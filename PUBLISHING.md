# Publishing ConfigWard

Publishing remains manual. The 0.2.0 distribution already exists on [PyPI](https://pypi.org/project/rossellforge-configward/); never attempt to overwrite it. The next release is 0.3.0.

## Verify the existing Trusted Publisher

Use the existing PyPI project, not a pending publisher for a new project. The maintainer has configured the new repository owner following the transfer.

| Field | Value |
| --- | --- |
| PyPI project name | rossellforge-configward |
| GitHub owner | rossell93 |
| Repository | configward |
| Workflow name | publish.yml |
| Environment | pypi |

Verify the [existing project publisher](https://pypi.org/manage/project/rossellforge-configward/settings/publishing/) and that the GitHub environment `pypi` restricts deployment to main. Never place passwords or API tokens in source files or issues.

## Release 0.3.0 checklist

1. Merge the release preparation PR only after its full test suite passes. Verify the resulting main commit and its CI.
2. On [GitHub Releases](https://github.com/rossell93/configward/releases/new), create tag `v0.3.0` targeting that exact verified commit, title the release `ConfigWard v0.3.0 — MCP conversion and editor integration`, and mark it as a pre-release (experimental software). Use the 0.3.0 section of CHANGELOG.md as release notes. Do not move an existing tag.
3. Download the `configward-vscode-vsix` artifact from the successful Tests run for the same commit, extract the VSIX, and attach it if desired. The extension version is independently 0.1.0; it is not a Marketplace listing. Its tests use a mocked editor API, not an actual editor host.
4. Open [Publish to PyPI](https://github.com/rossell93/configward/actions/workflows/publish.yml). Run from main with release tag v0.3.0 and publish **unchecked**. Confirm that compilation, Twine validation, both installed commands and distribution artifacts are successful.
5. Only after the dry run succeeds, run again with the same tag and publish checked. Verify that the isolated upload job succeeds and that the new version is listed on PyPI. Test installation in a clean virtual environment.
6. If publishing fails, inspect the logs and correct the cause. Never delete or overwrite a previously published distribution.

For future releases, increment the package version, update the release tag choice in publish.yml, and repeat the same process.

References: [Adding a Trusted Publisher](https://docs.pypi.org/trusted-publishers/adding-a-publisher/) and [Publishing with a Trusted Publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/).
