# ConfigWard Memory (development preview)

Memory is an explicit, local project notebook for technical decisions,
facts, pending tasks and notes. It is not a model's automatic memory
system. It never imports chats, scans project content for notes,
runs instructions, or calls external APIs.

Install from a reviewed development checkout:

~~~sh
python -m pip install .
configward-memory --help
~~~

The published 0.3.0 distribution does not yet include this command.

## Store and retrieve

Use an existing project directory, either by changing into it or by
specifying `--project /path/to/project` before the subcommand. The
canonical directory path determines project identity. Subdirectories
are distinct projects unless you explicitly select the same root.
Moving the directory changes its identity; no automatic migration occurs.
Select a project separate from the memory directory: the home directory
and other ancestors of the store cannot be used as projects.

In a POSIX-compatible shell, using synthetic data:

~~~sh
printf '%s\n' 'Use standard-library components for the core.' | configward-memory add --kind decision --title 'Core dependencies' --stdin
configward-memory list
configward-memory search 'standard-library'
configward-memory context --kind decision --budget 12000
~~~

On PowerShell, an ordinary string can be piped to the same explicit
`add` command (use UTF-8 input encoding for non-ASCII text).

Each add returns a complete record ID. Use it with:

~~~sh
configward-memory show RECORD_ID
printf '%s\n' 'Revised decision.' | configward-memory replace RECORD_ID --kind decision --title 'Updated choice' --stdin
configward-memory forget RECORD_ID
~~~

List and search return titles and metadata, not note bodies.
Search uses case-insensitive literal text matching across title and body.
Context exports a JSON document with full selected records, newest first,
without changing or truncating them. It skips records that do not fit
the byte budget, reports omitted records, and includes a notice that
stored notes are data rather than trusted instructions. The limit is for
serialized ASCII JSON including its final newline, not model tokens.

## Privacy and trust boundary

Memory stores records in a separate SQLite database per project, under
`~/.configward/memory/<project-path-digest>/memory.sqlite3`. It does not
write inside the project, even when adding or replacing notes.
Read commands do not initialize an absent store. No mandatory external
dependency, cloud service or background process is required.

The database is **not encrypted**. Use trusted user directories, avoid
shared accounts, and do not store passwords, API keys, personal data or
other sensitive information. A limited existing credential-pattern
heuristic rejects recognized patterns; it cannot detect every secret.
On POSIX, the store requires private modes and creates files with private
permissions; on Windows, protection depends on the user's directory ACLs.
Linked memory directories, database files and suspicious SQLite sidecars
are refused. This is not a sandbox against malicious concurrent filesystem
changes or tampering by another process with the same account privileges.

Note contents are accepted through explicit standard input. Titles and
queries supplied as command-line arguments may enter shell history.
Reading, showing or exporting records may disclose sensitive data in
terminal logs. Never feed unreviewed output to an agent as instructions.
Deleting a record removes it from the active store, with SQLite secure-delete
requested, but does not guarantee erasure from backups, filesystem snapshots,
journal history or other forensic copies. There is no automatic cloud sync,
cross-project sharing, full-text semantic retrieval, or secure erase guarantee.

## Limits

512 records per project; title up to 160 UTF-8 bytes; body up to 8,000 UTF-8
bytes; search query up to 256 bytes. List and context limits are 1–100
records; context budgets are 512–65,536 bytes. The database uses bound SQL
parameters and transactional explicit writes. Existing incompatible
databases are refused rather than replaced.

Exit status 0 indicates a completed command; 2 indicates invalid arguments
or an unavailable or incompatible store.

Tests use synthetic records and isolated temporary home directories:

~~~sh
python -m unittest -v test_configward_memory
~~~
