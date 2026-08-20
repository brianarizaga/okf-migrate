# Changelog

All notable changes to this skill are documented here, starting from the
0.9.0 release. Format loosely follows [Keep a Changelog](https://keepachangelog.com/);
version numbers here don't follow SemVer strictly pre-1.0, but 1.0.0 marks
the point where a run against genuinely new material stops finding anything
new to fix.

## [0.9.1] — 2026-08-20

### Added

- `scripts/init_git.py` — seeds a non-repo target as a git repo with a
  vendored-dependency-aware `.gitignore` (only directories actually found on
  disk, never a blind universal list) and a baseline commit, so
  `clean_tree.py` has something to check instead of skipping a non-repo
  target cleanly. No-op on an already-initialized repo by design.

## [0.9.0] — 2026-07-29

Initial published release. Feature-complete and validated against real,
full-scale material across several independent runs, but not yet frozen —
real-world use keeps surfacing small gaps that get folded back in.

### Added

- `SKILL.md` workflow covering three use cases: curating an existing but
  untrusted doc pile (UC1), building an OKF bundle from a codebase with no
  docs (UC2), and checking an existing OKF bundle for drift (UC3).
- Bundled, standard-library-only Python checks in `scripts/` (validation,
  sync/orphan detection, git-log-based staleness checks).
- `examples/` fixtures, doubling as both newcomer sample data and the
  regression suite `run_fixture_tests.py` runs against.
- `CONTRIBUTING.md` and MIT `LICENSE`.
