#!/usr/bin/env python3
"""Git init + gitignore seed — the companion mutator `clean_tree.py`'s non-repo
branch hands off to, so a target with a vendored dependency directory
(`node_modules/`, `__pycache__/`, ...) never gets one swept into the very
first commit before anyone's had a chance to ignore it.

Not a gate: always exits 0. `clean_tree.py` is the actual gate — re-run it
after this to confirm the target is now clean. Idempotent: if the target is
already a git repo, this is a deliberate no-op (see the module-level note
below); if `.gitignore` already exists, only the missing entries are appended,
under a marker comment, never overwriting what's there.

Detection is two-tier, not a flat list, because not every directory name
worth ignoring is equally safe to ignore on name alone:

- Tier 1 (`TIER1_DIRS`): never legitimately hand-authored/checked-in content.
  Ignored the moment a directory with that exact name exists anywhere under
  the target (any depth — a monorepo can have more than one `node_modules/`).
  No manifest needed.
- Tier 2 (`TIER2_DIRS`): plausible as real, intentionally tracked content (a
  static site's committed `build/` output, an unrelated `target/` folder) as
  well as a build/cache directory — only ignored if a corroborating manifest
  file is *also* present at the target root.
- `vendor/` is deliberately in neither tier and never auto-ignored: Go and PHP
  projects routinely commit it on purpose (a real vendoring pattern, not a
  cache), so even a manifest correlation isn't enough signal. Left for a human
  to decide if it ever comes up.

A bare directory name in `.gitignore` (e.g. `node_modules/`, no leading or
interior slash) matches that name at *any* depth by git's own pattern rules —
so entries here are written as bare names, not full relative paths, and
detection only needs to know a name exists somewhere, not enumerate every
occurrence.

**Nested git repos are a separate, unconditional case, not a tier**: any
subdirectory that itself contains a `.git` entry gets its specific relative
path (not a bare name — this is about *that* directory, not every directory
sharing its name) added to `.gitignore` and is never descended into further.
Found by testing this script against real, previously-unseen projects: a bare
`git add -A` folds a nested repo in as a submodule-style gitlink (mode
`160000`, a commit pointer, not the directory's actual files) instead of
erroring — silently, with no `.gitmodules` to explain it, so the directory
looks tracked but its content never actually lands in the new commit, and a
nested repo with its own uncommitted changes makes `clean_tree.py` report
dirty indefinitely (its "changed content" status can't be resolved by
anything this script does).
Excluding it outright is the same "unambiguous enough to need no manifest"
judgment Tier 1 uses, just for a directory identified by having its own
`.git` rather than by name.
"""
import os
import sys
import json
import argparse
import subprocess

TIER1_DIRS = {"node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".next"}

# Tier 2 name -> the root-level manifest file(s) that must also be present
# before that name gets auto-ignored. Any one of the listed manifests is
# enough to corroborate.
TIER2_DIRS = {
    "dist": {"package.json"},
    "build": {"package.json"},
    "target": {"Cargo.toml"},
}

ALWAYS_IGNORE = [".DS_Store"]

MARKER = "# okf-migrate: seeded before first commit"

FALLBACK_GIT_NAME = "okf-migrate"
FALLBACK_GIT_EMAIL = "okf-migrate@localhost"


def _run(args, cwd, check=True):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=check)


def _is_git_repo(root):
    try:
        _run(["git", "rev-parse", "--show-toplevel"], cwd=root)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def _walk_root(root):
    """Single walk of the target: collects directory basenames present
    anywhere under root, and the relative paths of any subdirectory that
    itself contains a `.git` entry (a nested repo) — pruned from further
    descent the moment one is found, both because there's no reason to look
    for vendor dirs inside a repo that's being excluded wholesale anyway, and
    to avoid walking into a large nested `.git` history unnecessarily.
    Excludes the root's own `.git` should one already exist (defensive only —
    this function only runs on the non-repo path)."""
    dir_names = set()
    nested_repos = []
    for dirpath, dirnames, _filenames in os.walk(root):
        if dirpath != root and ".git" in os.listdir(dirpath):
            rel = os.path.relpath(dirpath, root).replace(os.sep, "/")
            nested_repos.append(rel)
            dirnames[:] = []
            continue
        if ".git" in dirnames:
            dirnames.remove(".git")
        dir_names.update(dirnames)
    return dir_names, sorted(nested_repos)


def _detect_entries(root):
    present_dirs, nested_repos = _walk_root(root)
    root_files = set(os.listdir(root)) if os.path.isdir(root) else set()

    entries = []
    for name in sorted(TIER1_DIRS):
        if name in present_dirs:
            entries.append(f"{name}/")

    for name in sorted(TIER2_DIRS):
        manifests = TIER2_DIRS[name]
        if name in present_dirs and manifests & root_files:
            entries.append(f"{name}/")

    entries.extend(f"{rel}/" for rel in nested_repos)
    entries.extend(ALWAYS_IGNORE)
    return entries, nested_repos


def _write_gitignore(root, entries):
    path = os.path.join(root, ".gitignore")
    existing_lines = []
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            existing_lines = [line.rstrip("\n") for line in f]

    existing_set = {line.strip() for line in existing_lines}
    to_add = [e for e in entries if e not in existing_set]
    if not to_add:
        return []

    lines = list(existing_lines)
    if lines and lines[-1].strip() != "":
        lines.append("")
    if MARKER not in existing_set:
        lines.append(MARKER)
    lines.extend(to_add)

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    return to_add


def _ensure_git_identity(root):
    """If no user.name/user.email resolves at all (local or global), set a
    local-only fallback so the baseline commit doesn't fail on a machine with
    no git identity configured yet. Never overrides an identity that already
    resolves, so a real user's global config is always left alone."""
    for key, fallback in (("user.name", FALLBACK_GIT_NAME), ("user.email", FALLBACK_GIT_EMAIL)):
        result = _run(["git", "config", key], cwd=root, check=False)
        if result.returncode != 0 or not result.stdout.strip():
            _run(["git", "config", key, fallback], cwd=root)


def run(root):
    abs_root = os.path.abspath(root)

    if _is_git_repo(abs_root):
        return {
            "already_git_repo": True,
            "gitignore_written": False,
            "gitignore_entries_added": [],
            "nested_repos_ignored": [],
            "committed": False,
        }

    entries, nested_repos = _detect_entries(abs_root)
    added = _write_gitignore(abs_root, entries)

    _run(["git", "init", "-q"], cwd=abs_root)
    _ensure_git_identity(abs_root)
    _run(["git", "add", "-A"], cwd=abs_root)
    _run(["git", "commit", "-q", "-m", "baseline"], cwd=abs_root)

    return {
        "already_git_repo": False,
        "gitignore_written": len(added) > 0,
        "gitignore_entries_added": added,
        "nested_repos_ignored": nested_repos,
        "committed": True,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    args = parser.parse_args()
    result = run(args.root)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
