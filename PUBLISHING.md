# Publishing ConfigWard

Publishing remains manual. Versions 0.2.0 and 0.3.0 have already been uploaded to [PyPI](https://pypi.org/project/rossellforge-configward/). The [v0.3.0 publication run](https://github.com/rossell93/configward/actions/runs/47554793575) succeeded. Never attempt to upload the same distribution filenames again. Version 0.4.0 was uploaded successfully in [publication run 47582668535](https://github.com/rossell93/configward/actions/runs/47582668535) following the successful tagged dry run. Do not rerun an upload of 0.4.0. The next release checklist concerns 0.5.0. Confirm its current status separately on [GitHub Releases](https://github.com/rossell93/configward/releases) and [PyPI release history](https://pypi.org/project/rossellforge-configward/#history); do not upload existing distributions again.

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

## 0.5.0 release checklist

1. Merge the release preparation PR only after its full test suite passes. Verify the resulting main commit and its CI. The Tests package job retains validated wheel/source archives plus SHA-256 checksums in the `configward-python-distributions` artifact. This is a build artifact, not a PyPI publication. The 0.5.0 competitive benchmark is still unrun; do not claim a winner in release notes.
2. On [GitHub Releases](https://github.com/rossell93/configward/releases/new), create a new version tag targeting that exact verified commit, title the release appropriately, and mark it as a pre-release while the project remains experimental. Use the corresponding CHANGELOG.md section as release notes. Do not move an existing tag.
3. Download the `configward-vscode-vsix` artifact from the successful Tests run for the same commit, extract the VSIX, and attach it if desired. The extension version is maintained independently. Its tests use a mocked editor API, not an actual editor host.
4. Open [Publish to PyPI](https://github.com/rossell93/configward/actions/workflows/publish.yml). Verify that the workflow's version choice is `v0.5.0`, then run from main with the new release tag and publish **unchecked**. Confirm that the tag is in main history, all Python regression tests, Twine validation, source-distribution tests, and all fifteen installed-tool smoke checks, the advanced installed-module tests, the frozen benchmark replay/design tests and actual JUnit gate check succeed. The workflow retains an isolated OIDC upload job.
5. Only after the dry run succeeds, run again with the same tag and publish checked. Verify that the isolated upload job succeeds and that the new version is listed on PyPI. Test installation in a clean virtual environment.
6. If publishing fails, inspect the logs and correct the cause. Never delete or overwrite a previously published distribution.

For future releases, increment the package version, update the release tag choice in publish.yml, and repeat the same process.

References: [Adding a Trusted Publisher](https://docs.pypi.org/trusted-publishers/adding-a-publisher/) and [Publishing with a Trusted Publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/).
