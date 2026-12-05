# Publishing ConfigWard

The package [rossellforge-configward](https://pypi.org/project/rossellforge-configward/) is already published at version 0.2.0. Repository ownership moved to `rossell93`; existing PyPI distributions remain unchanged. Publishing remains manual.

## Update the Trusted Publisher after repository transfer

1. Sign in to the existing PyPI maintainer account and open [the project's publishing settings](https://pypi.org/manage/project/rossellforge-configward/settings/publishing/).
2. Add a new **GitHub Trusted Publisher for the existing project**, not a pending publisher for a new project:

| Field | Value |
| --- | --- |
| PyPI project name | rossellforge-configward |
| GitHub owner | rossell93 |
| Repository | configward |
| Workflow name | publish.yml |
| Environment | pypi |

3. Verify the new publisher and remove the obsolete publisher for `rossell93d-star/configward`. Do not remove the package or its existing releases.
4. Verify that the GitHub environment `pypi` exists and restricts deployment to main. Never paste passwords or access tokens into a GitHub file or issue.

## Future releases

Open [Publish to PyPI](https://github.com/rossell93/configward/actions/workflows/publish.yml). For the first run after migration, select the existing release v0.2.0 and leave publish unchecked to validate the build. **Do not upload v0.2.0 again**: published PyPI distribution filenames cannot be reused.

To publish a new version, increment the package version, test and create a new verified GitHub release, then add its tag to the workflow choices. Run the workflow from main with that new tag and publish unchecked. Review the build artifacts and tests before running with publish checked. The isolated upload job uses short-lived OIDC authentication.

Check the PyPI listing and installation in a clean virtual environment.

References: [Adding a Trusted Publisher](https://docs.pypi.org/trusted-publishers/adding-a-publisher/) and [Publishing with a Trusted Publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/).
