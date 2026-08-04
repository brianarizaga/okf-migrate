## 2026-07-01
Initial fixture created: doc-a.md, doc-c.md, doc-d.md, doc-e.md, doc-f.md, index.md.

## 2026-07-06
Added doc-h.md (unquoted-colon-in-value planted case) and a misspelled `.okignore`
at the fixture root (ignore-filename-typo planted case) — both gaps found during a
real-world migration run, not anticipated by the original fixture set.

This fixture is now also exercised by `run_fixture_tests.py` (maintainer-only —
not invoked by SKILL.md or any runtime check), which asserts its exact expected
issue/orphan/stale/mismatch sets rather than relying on manual JSON eyeballing.
