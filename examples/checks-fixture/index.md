# Checks Fixture Bundle

Deliberately-planted problems for testing the mechanical checks (`scripts/`) —
each check must flag every planted problem here and nothing else.

## Active
* [Doc A](doc-a.md) — a clean, valid content file (control case, should raise no issues).
* [Missing Doc](doc-missing.md) — a dangling link; this file does not exist on disk.

## Reference
* [Doc D](doc-d.md) — has frontmatter but is missing the `type` field.
* [Doc E](doc-e.md) — has a stale timestamp, older than the staleness threshold.
* [Doc F](doc-f.md) — has two leftover `---` blocks (unresolved frontmatter collision).
* [Doc G](doc-g.md) — added without a matching `log.md` entry (log-check's planted case).
* [Doc H](doc-h.md) — valid otherwise, but its `description` has an unquoted colon that a real YAML parser rejects.

Also planted at the fixture root: a misspelled `.okignore` (should be `.okfignore`) — the checks
should flag it directly rather than silently ignoring `doc-c.md`, the file it (incorrectly) names.
