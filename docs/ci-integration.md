# GitHub Actions integration

ConfigWard can run as a reusable composite action, checking the repository
you have already checked out. The integration is a development preview until
its pull request is merged and a release that includes it is published.

Example workflow (replace the placeholder with a reviewed full commit SHA
that contains the action):

~~~yaml
name: Agent configuration checks
on: [push, pull_request]
permissions:
  contents: read
jobs:
  configward:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
        with:
          persist-credentials: false
      - uses: rossell93/configward@REPLACE_WITH_REVIEWED_COMMIT_SHA
        with:
          path: .
          strict: 'false'
~~~

The action sets up Python 3.13 and runs the CLI from its own source. It needs
no API keys, runtime packages or write permissions. It never launches MCP
servers or executes configuration commands. It prints a JSON report to the
workflow log and uses the CLI exit codes.

| Input | Default | Behavior |
| --- | --- | --- |
| path | . | Scan an existing directory within the checked-out workspace. |
| strict | false | Set to true to fail on warnings too. |

Exit codes: 0 means no blocking findings, 1 means findings failed the chosen
policy, 2 means invalid action inputs. The workspace must already be checked
out; absolute paths and paths that escape it are rejected.

Use least-privilege permissions, review and pin actions to immutable commit
SHAs, and avoid using privileged pull_request_target workflows for untrusted
code. ConfigWard's credential detection is limited and is not a security
guarantee. Never include real secrets in example configurations.

For the released CLI without the composite action, install
`rossellforge-configward==0.2.0` from PyPI and run `configward .`.
