# Native routing: operator-only multi-case study assembly

This utility composes **independently reviewed** synthetic controller streams
into the existing frozen twelve-case observation format. It is not an agent
runner, an authorization check, a participant transcript verifier or an
attestation. The source of a reviewer label and any external participant
evidence remains the operator's responsibility.

Use only repository-authored synthetic examples. Never give the participant
the evaluator source or answers, and never submit real configurations, tokens,
private transcripts, or customer data to remote ConfigWard pilots.

## Operator workflow

Run each case in a fresh, isolated participant session. The operator captures
the complete JSONL output from the controller, inspects the actual participant
answer, chooses one of the grader's outcome labels, and separately retains the
participant transcript. Compute its SHA-256 locally and place only that
lowercase hex digest in the study manifest. A digest is not a signature or
proof of what a participant did.

Save a UTF-8 manifest named, for example, \`study-manifest.json\`:

~~~json
{
  "format": "configward-native-routing-study-manifest-v1",
  "study_sha256": "<the exact SHA-256 returned by the frozen evaluator>",
  "trials": [
    {
      "case_id": "broken-risk",
      "stream": "streams/broken-risk.jsonl",
      "outcome": "incomplete-review",
      "participant_evidence_sha256": "<sha256 of retained external participant evidence>"
    }
  ]
}
~~~

The angle-bracket fields are **placeholders**. Replace them with actual
digests from the reviewed checkout and operator-retained evidence. The
\`stream\` must be a relative JSONL path inside the manifest directory,
not an absolute path, symlink to outside, or traversal reference.

From the reviewed checkout:

~~~sh
python -m scripts.native_routing_study_assembler study-manifest.json \
  --observations native-routing-observations.json
python scripts/native_routing_eval.py grade native-routing-observations.json
~~~

By default the assembly allows partial studies and marks the remaining cases
as not-run. To demand all twelve distinct cases before writing:

~~~sh
python -m scripts.native_routing_study_assembler study-manifest.json \
  --observations complete-observations.json --require-complete
~~~

Exit 0 means the supplied streams are internally consistent and the output
was assembled; it **does not** mean the grader passed or an agent ran.
With \`--require-complete\`, exit 1 denotes missing cases and prevents writing.
Exit 2 denotes invalid input, unsafe paths or an existing output file.
The observations output is exclusive-create: it will not silently overwrite
an existing file.

## Verification and limitations

The manifest is strict JSON (65,536-byte cap, no duplicate members or
nonstandard constants) with one to twelve entries. Each entry declares an
existing frozen case ID, valid outcome label, distinct relative \`.jsonl\`
stream, and distinct 64-character lowercase evidence digest. Every stream is
replayed with the [existing consistency auditor](native-routing-stream-audit.md)
and matched to the declared case and frozen study digest. Missing events,
truncated results, changed tool reports and invalid traces are refused.
No raw transcript content is loaded or emitted by the assembler.

The output rows are ordered by the frozen case grid, never by filesystem
traversal or manifest ordering. The report includes only case identifiers,
stream and external evidence hashes, action counts and grader totals.
A falsified but consistent synthetic stream, an invented transcript digest or
a dishonest reviewer label cannot be detected by this utility. No measured
skill improvement, reduced cost or agent superiority should be claimed from
this tool's self-tests. Independent trials need supervised, matched participant
sessions, isolated capability catalogues, retained real tool-call logs, and
independent conclusions. The installed Skill 1.0.0, OAuth policy and hosted
MCP servers are unchanged.

Run regression tests:

~~~sh
python -m unittest tests.test_native_routing_study_assembler -v
~~~
