# Practical Workflow exercise (synthetic)

The goal is to preserve independent evidence when a source changes, not to
measure human or agent speed. The four-task example uses an invented unit
price of EUR 12, a quote for four units, its review, and an unrelated pickup
notice. No real project files, agents, providers or network are needed.

With a reviewed ConfigWard 0.5.0 environment installed (see
[installation](../../docs/installation.md)), from the reviewed checkout run:

~~~sh
python -I bench/workflow-practical-01/replay.py
~~~

The script calls the installed Workflow CLI in isolated Python processes,
uses a fresh temporary directory, does external arithmetic and text checks,
then records those observations explicitly. It never writes to the checkout or
opens existing project plans. It fails on an unexpected status or any mutation
of the original plan snapshots; the temporary fixtures are removed on exit.

## Expected observations

| Stage | Expected |
| --- | --- |
| Initial | 2 ready, 2 blocked |
| Premature quote record | Exit 2 |
| Recorded completion | 4 tasks, 20/20 phases, gate exit 0 |
| Change source price to 15 | Gate still complete until explicit reopen |
| Reopen source | Gate exit 1, 5/20 phases remain |
| Reopened tasks | Source ready, quote/review blocked, pickup complete |
| Original plan snapshots | 21 unchanged |

One local run of the 0.5.0 development wheel built by GitHub Actions on commit
`dc9d5e0afc08c82875bbf5489104539aefb8f6b0` produced these results with 27 CLI
invocations, including 20 explicit records. The repeated record calls are
a potential usability cost. There was no independent comparison with a human
or agent, and no timing or cost claim.

Workflow does not check the actual source files. A recorded-complete status
means the evidence log has the required phases, not that tests really ran,
that a revision is current, or that a task is accurate. The explicit reopen
operation is essential when evidence is no longer applicable.
