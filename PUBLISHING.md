# Publishing ConfigWard

Publishing remains manual. Versions 0.2.0 and 0.3.0 have already been uploaded to [PyPI](https://pypi.org/project/rossellforge-configward/). The [v0.3.0 publication run](https://github.com/rossell93/configward/actions/runs/47554793575) succeeded. Never attempt to upload the same distribution filenames again. Version 0.4.0 was uploaded successfully in [publication run 47582668535](https://github.com/rossell93/configward/actions/runs/47582668535) following the successful tagged dry run. Do not rerun an upload of 0.4.0. The 0.5.0 GitHub pre-release is published separately; PyPI remains at the documented 0.4.0 release. The [0.5.1a6 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a6) is published from `5b297890ec72dff94d5faebfdee30486d942da4c`, separately from PyPI. The [0.5.1a5 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a5) is published from `790cbf55abd87f3d1cbaf7ab532f7bd88151c852`, separately from PyPI. The [0.5.1a4 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a4) is published from `ee0dc65cfa304b47b5f54cd470868c8aabe55bd7`, separately from PyPI. The [0.5.1a3 GitHub pre-release](https://github.com/rossell93/configward/releases/tag/v0.5.1a3) is published from `e5015d10f4cce9b7d93ca757f9272f83922a3475`, separately from PyPI. The previous 0.5.1a2 GitHub pre-release remains unchanged. Current main may contain later changes. Confirm its current status separately on [GitHub Releases](https://github.com/rossell93/configward/releases) and [PyPI release history](https://pypi.org/project/rossellforge-configward/#history); do not upload existing distributions again.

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

## 0.5.1a7 source candidate checklist (pending; not published)

The 0.5.1a7 alpha source candidate is not a downloadable release. Keep the verified 0.5.1a6 GitHub wheel, tag, digest and documentation recommendation unchanged until an independently verified new release exists. PyPI 0.4.0 remains available separately. No tag, release, upload or workflow dispatch is part of source preparation.

1. Merge the preparation PR only after all 15 Tests jobs and Secure auth preview succeed; verify the exact resulting main revision and its full post-merge CI.
2. Download the Python distribution artifact from that exact successful main Tests run. Verify its artifact digest and individual SHA-256 checksums, wheel and source archive names, package metadata and Twine validation. Review the rendered package description and canonical installation links. Verify the source archive regression suite and install the wheel offline in a fresh environment; confirm version 0.5.1a7, all fifteen tools, synthetic Scanner/Doctor checks, the editor-fragment review pipeline, advanced installed-module tests, migration and actual JUnit gate evidence. Do not execute example MCP commands or reuse older assets.
3. Only with explicit approval for a GitHub pre-release, create the new tag `v0.5.1a7` targeting the exact verified main revision, mark it as a pre-release and attach the matching verified wheel, source archive and SHA-256 manifest. Verify the new tag, artifact hashes and public release links before changing the documentation recommendation. Never move an existing tag or overwrite an existing release. Skill, plugin and extension versions remain independent.
4. There is no PyPI dry run, upload or marketplace submission authorized by this source candidate. The manual workflow retains the existing verified `v0.5.1a6` default and `publish=false`; the added candidate tag choice is not evidence that a release exists. Any future PyPI dry run or publication requires separate explicit approval and an existing independently verified tag. Do not dispatch the workflow as part of this preparation.

## GitHub-only 0.5.1a6 release checklist (completed)

Published and verified on 2026-12-27 from exact revision `5b297890ec72dff94d5faebfdee30486d942da4c`. All 15 Tests jobs and the separate security contract passed before and after the merge; the [tag Tests run](https://github.com/rossell93/configward/actions/runs/52132698367) also passed. The [main Tests run 52129276661](https://github.com/rossell93/configward/actions/runs/52129276661) provided the verified wheel, source archive and SHA-256 manifest. The exact wheel was installed offline in a fresh Linux environment; all fifteen help commands, Scanner coverage on the matching portable fixture (2/2 files read, no findings) and Doctor without diagnostics passed. The [release](https://github.com/rossell93/configward/releases/tag/v0.5.1a6) contains those same three artifacts and digests. Do not recreate the tag, overwrite assets or rerun publication. No PyPI publication, PyPI dry run or marketplace submission was part of this release.

## 0.5.1a6 PyPI publication checklist (pending separate approval)

The GitHub pre-release does not authorize a PyPI publication. The existing PyPI 0.4.0 distribution remains independently available. A separately authorized PyPI dry run must use the existing verified `v0.5.1a6` tag with `publish=false` on main. Verify the existing Trusted Publisher and the restricted `pypi` environment separately; the default remains unchecked, and tagged revision, package version, build and test checks must pass. No upload is performed during the dry run.

Actual PyPI publication requires separate explicit approval after the dry run succeeds. Confirm the distribution filenames and version are new, then verify the uploaded pre-release and its explicit-version installation in a clean environment. A normal installation should continue to select the published non-pre-release version unless a newer one is available. Do not republish or overwrite existing distributions.

## GitHub-only 0.5.1a5 release checklist (completed)

Published and verified on 2026-12-27 from exact revision `790cbf55abd87f3d1cbaf7ab532f7bd88151c852`. All 15 Tests jobs and the separate security contract passed before and after the merge. The [main Tests run 52078760481](https://github.com/rossell93/configward/actions/runs/52078760481) provided the verified wheel, source archive and SHA-256 manifest. The exact wheel was installed offline in a fresh Linux environment; all fifteen help commands, Scanner/Doctor checks and a synthetic fresh-target migration preview/export/verify passed. The [release](https://github.com/rossell93/configward/releases/tag/v0.5.1a5) contains those same artifacts and digests. Do not recreate the tag, overwrite assets or rerun publication. No PyPI publication or marketplace submission was part of this release.

## GitHub-only 0.5.1a4 release checklist (completed)

Published and verified on 2026-12-27 from exact revision `ee0dc65cfa304b47b5f54cd470868c8aabe55bd7`. All 15 jobs and the separate security contract passed before and after the merge. The [main Tests run 52058568430](https://github.com/rossell93/configward/actions/runs/52058568430) provided the verified wheel, source archive and SHA-256 manifest. The exact wheel was installed offline in a fresh Linux environment; all fifteen help commands and Scanner/Doctor coverage passed. The [release](https://github.com/rossell93/configward/releases/tag/v0.5.1a4) contains those same artifacts and digests. Do not recreate the tag, overwrite assets or rerun publication. No PyPI publication or marketplace submission was part of this release.

## GitHub-only 0.5.1a3 release checklist (completed)

Published and verified on 2026-12-26 from exact revision `e5015d10f4cce9b7d93ca757f9272f83922a3475`. The [main Tests run 51971789069](https://github.com/rossell93/configward/actions/runs/51971789069) provided the verified wheel, source archive and SHA-256 manifest. The separate security contract also passed; the exact wheel was installed offline in a fresh Linux environment. The [release](https://github.com/rossell93/configward/releases/tag/v0.5.1a3) contains those same artifacts and digests. Do not recreate the tag, overwrite its assets or rerun publication. No PyPI publication or marketplace submission was part of this release. Check the rendered package description and canonical installation links before any separately approved future PyPI publication.

## Historical GitHub-only 0.5.1a2 checklist (completed)

Published and verified on 2026-12-26. The original Python distributions were
from [main Tests run 51922066748](https://github.com/rossell93/configward/actions/runs/51922066748). Do not recreate the tag, overwrite its assets or rerun publication.

1. Merge the preparation PR only after all checks pass; verify the exact main revision and post-merge CI, including the actual JUnit input-bound gate test.
2. Download the Python distribution artifact from that exact successful Tests run. Verify its artifact digest and the individual wheel and source archive checksums. Install the wheel offline in a fresh environment and verify the installed package version, tool list and synthetic scan.
3. Create a new GitHub pre-release targeting the exact verified commit, using tag `v0.5.1a2`. Attach the matching wheel and source archive and SHA-256 manifest. Verify the tag and uploaded hashes before and after publication. Do not reuse any earlier release assets as new-version artifacts.
4. Do not run `publish.yml` for this candidate. No PyPI publication or marketplace submission is part of this release. The VS Code extension and skill/plugin have independent versions.

## Historical 0.5.0 release checklist (PyPI requires separate approval)

1. Merge the release preparation PR only after its full test suite passes. Verify the resulting main commit and its CI. The Tests package job retains validated wheel/source archives plus SHA-256 checksums in the `configward-python-distributions` artifact. This is a build artifact, not a PyPI publication. The 0.5.0 competitive benchmark is still unrun; do not claim a winner in release notes.
2. On [GitHub Releases](https://github.com/rossell93/configward/releases/new), create a new version tag targeting that exact verified commit, title the release appropriately, and mark it as a pre-release while the project remains experimental. Use the corresponding CHANGELOG.md section as release notes. Do not move an existing tag.
3. Download the `configward-vscode-vsix` artifact from the successful Tests run for the same commit, extract the VSIX, and attach it if desired. The extension version is maintained independently. Its tests use a mocked editor API, not an actual editor host.
4. Open [Publish to PyPI](https://github.com/rossell93/configward/actions/workflows/publish.yml). Verify that the workflow's version choice is `v0.5.0`, then run from main with the new release tag and publish **unchecked**. Confirm that the tag is in main history, all Python regression tests, Twine validation, source-distribution tests, and all fifteen installed-tool smoke checks, the advanced installed-module tests, the frozen benchmark replay/design tests and actual JUnit gate check succeed. The workflow retains an isolated OIDC upload job.
5. Only after the dry run succeeds, run again with the same tag and publish checked. Verify that the isolated upload job succeeds and that the new version is listed on PyPI. Test installation in a clean virtual environment.
6. If publishing fails, inspect the logs and correct the cause. Never delete or overwrite a previously published distribution.

For an independently approved future PyPI release, increment the package version, update the release tag choice in publish.yml, and repeat the applicable process. GitHub-only candidates do not require a change to that workflow.

References: [Adding a Trusted Publisher](https://docs.pypi.org/trusted-publishers/adding-a-publisher/) and [Publishing with a Trusted Publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/).
