#!/usr/bin/env python3
"""Clean-tree check (PRD §5.4) — the first safety gate: before any step that
moves, archives, renames, or deletes a file, confirm the target is a git repo
and `git status` is clean. Git history is the rollback mechanism this project
relies on instead of a "copy the project first" reminder a user could skip —
so a non-git target or an unclean tree is a hard stop, not a warning.
"""
import os
import sys
import json
import subprocess


def run(root):
    abs_root = os.path.abspath(root)
    try:
        toplevel = subprocess.run(
            ["git", "-C", abs_root, "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        return {"clean": False, "is_git_repo": False, "reason": f"not a git repo: {e}"}

    out = subprocess.run(
        ["git", "-C", toplevel, "status", "--porcelain", "--untracked-files=all", "--", abs_root],
        capture_output=True, text=True, check=True,
    ).stdout

    dirty_lines = [line for line in out.splitlines() if line.strip()]
    if dirty_lines:
        return {
            "clean": False,
            "is_git_repo": True,
            "reason": "git status is not clean — commit or stash before any destructive step",
            "dirty_files": dirty_lines,
        }
    return {"clean": True, "is_git_repo": True, "reason": None}


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    result = run(root)
    print(json.dumps(result, indent=2))
    return 0 if result["clean"] else 1


if __name__ == "__main__":
    sys.exit(main())
