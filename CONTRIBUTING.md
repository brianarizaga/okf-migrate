# Contributing

Thanks for looking at this. The short version: `scripts/` holds the mechanical
checks, `SKILL.md` holds the workflow that calls them, `examples/` holds the
fixtures both are tested against, and `run_fixture_tests.py` is how you check
you haven't broken any of it.

This is a solo-maintained project, so review bandwidth is limited — PRs are
welcome, but expect it to take a while before one gets a response, especially
anything larger than a small, focused fix. A small PR against a real,
reproducible gap (with a fixture and a passing `run_fixture_tests.py` run) is
much easier to review quickly than a large one. If you're unsure whether an
idea is worth the effort before writing code, open an issue first and ask.

## Running the tests

```bash
python3 run_fixture_tests.py
```

No setup beyond a Python 3 interpreter — the runner and everything it tests
are standard-library only, same as the rest of the skill. It builds a
couple of throwaway git repos under a temp directory for the checks that read
git history (`log_check.py`), and cleans them up when it's done. Expect
output like:

```
[PASS] validate.py: checks-fixture exact issue set
[PASS] sync_check.py: checks-fixture orphan
...
All N tests passed.
```

A failure prints the mismatch between the expected and actual result for that
one assertion — that's usually enough to see what changed.

Run it after touching anything in `scripts/`, and again after touching
anything in `examples/` (a fixture edit can change what a check is supposed
to find just as easily as a script edit can).

## Fixtures aren't sample data

`examples/` does double duty: it's what a newcomer copies out to try the
skill safely (see the README's "Use it" section), and it's this test
runner's regression data — the exact same directories, read twice for two
different reasons.

That means `examples/uc1-realistic/`, `examples/uc2-realistic/`, and
`examples/uc3-maintenance/` are not free to hand-edit. `run_fixture_tests.py`
asserts specific, exact findings against them (a specific orphaned file, a
specific unlogged move) — editing a fixture's content without also updating
the assertion that reads it will produce a test failure that has nothing to
do with whatever you were actually trying to fix. If a fix genuinely needs
new fixture coverage, add a new planted case (or a new fixture) and a
matching assertion in `run_fixture_tests.py` in the same change, rather than
altering what's already there.

`examples/checks-fixture/` is the exception worth knowing about: it's
purpose-built, one planted problem per mechanical check, entirely for
`run_fixture_tests.py`'s own use — it isn't part of the README's "try it
first" walkthrough the way the three realistic fixtures are.

`examples/init-fixture-node/`, `-python/`, `-mixed/`, and `-none/` are the
same kind of purpose-built, test-only fixture, for `scripts/init_git.py`
specifically — none of the four is meant to already be a git repo (that's the
whole scenario being tested), so `run_fixture_tests.py` copies each into a
fresh, non-git temp directory before running `init_git.py` against it, rather
than reusing the `temp_git_repo()` helper the other tests use.

The three small fixtures (`uc1-corpus/`, `uc2-codebase/`, `uc3-bundle/`) are
mode-detection examples only — they're not read by `run_fixture_tests.py`,
so they're lower-stakes to adjust if a detection edge case needs a new
example.

## What a PR should touch

- **Fixing or extending a mechanical check** — the change belongs in
  `scripts/`, with a matching case added to `examples/checks-fixture/` (or an
  assertion added to `run_fixture_tests.py` against an existing fixture) so
  the fix has a regression test, not just a description in the PR.
- **Changing workflow or orchestration** (what the skill asks, in what order,
  which gate fires when) — that's `SKILL.md`. If the change is user-visible
  (a new mode, a new flag, different output), update `README.md` in the same
  PR — it's the only doc a new user actually reads before trying the skill.
- **Anything that changes what a fixture is meant to demonstrate** — update
  both the fixture and the assertion reading it together; see above.

Before opening a PR, run `python3 run_fixture_tests.py` and make sure it's
clean. If you touched `scripts/full_check.py` or anything it calls, it's
also worth running it directly against a copied-out fixture to sanity-check
the JSON output by eye:

```bash
python3 scripts/full_check.py /path/to/a/copied/fixture
```
