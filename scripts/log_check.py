#!/usr/bin/env python3
"""Log-check (PRD §5.1) — the check that directly targets this project's own
twice-missed failure mode (decision-log: index.md/log.md drift).

Cross-references markdown files that changed on disk (via `git status --porcelain`,
staged + unstaged + untracked) against `log.md`'s content: any changed content file
whose basename never appears anywhere in `log.md` is flagged as a possible missed
entry. This is a heuristic (a substring match, not a guarantee the entry actually
describes the right change) — it exists to catch the silent-omission case, not to
grade the quality of existing log entries.

Non-git targets aren't a failure: this check is informational and skips cleanly.
"""
import os
import re
import sys
import json
import subprocess

sys.path.insert(0, os.path.dirname(__file__))
from okf_common import read_text

STATUS_TO_KIND = {
    "A": "added", "M": "modified", "D": "deleted", "R": "renamed",
    "C": "copied", "?": "untracked", "U": "unmerged",
}


def git_changed_files(root):
    # git status paths are relative to the repo root (or cwd), not to an arbitrary
    # target subdirectory — must scope with a pathspec and remap paths back to
    # `root`, otherwise a target that isn't itself a repo root picks up unrelated
    # changes elsewhere in the same repo. --untracked-files=all expands whole-
    # directory "??" entries into individual files (needed for a never-committed
    # fixture directory, where the default would collapse it into one line).
    abs_root = os.path.abspath(root)
    try:
        toplevel = subprocess.run(
            ["git", "-C", abs_root, "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        out = subprocess.run(
            ["git", "-C", toplevel, "status", "--porcelain", "--untracked-files=all", "--", abs_root],
            capture_output=True, text=True, check=True,
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        return None, str(e)

    changed = []
    for line in out.splitlines():
        if not line.strip():
            continue
        code = line[:2]
        rest = line[3:]
        path = rest.split(" -> ")[-1] if " -> " in rest else rest
        path = path.strip().strip('"')
        kind = STATUS_TO_KIND.get(code.strip()[-1] if code.strip() else "?", "changed")
        if code.strip() in ("??",):
            kind = "untracked"
        rel_to_root = os.path.relpath(os.path.join(toplevel, path), abs_root)
        changed.append({"path": rel_to_root, "kind": kind})
    return changed, None


def run(root):
    changed, err = git_changed_files(root)
    if err is not None:
        return {"skipped": True, "reason": f"not a git repo or git unavailable: {err}"}

    log_path = os.path.join(root, "log.md")
    log_text = read_text(log_path) if os.path.isfile(log_path) else ""
    if not os.path.isfile(log_path):
        return {"skipped": False, "error": "no log.md at root", "mismatches": []}

    # Tokenize rather than a raw substring test: a raw `basename in log_text` false-
    # negatives whenever the changed basename happens to be a substring of a
    # *different*, already-logged filename (e.g. renaming to "onboarding.md" slips
    # past undetected if "guide-onboarding.md" is already mentioned elsewhere in
    # log.md) — caught while building examples/uc3-maintenance/. Tokens are
    # filename-shaped runs of word chars/dots/dashes, so "guide-onboarding.md" and
    # "onboarding.md" are distinct tokens even though one contains the other.
    #
    # A trailing "." also needs stripping per token: `[\w.-]+` greedily swallows a
    # sentence-ending period right after a filename (prose like "...ref-api.md."
    # tokenizes to "ref-api.md." not "ref-api.md"), producing a false-positive
    # mismatch for a file that genuinely is mentioned in log.md. Found live
    # re-running this check against examples/uc3-bundle's own log.md ("Added
    # roadmap.md and ref-api.md.") while building a fixture-assertion test harness.
    raw_tokens = re.findall(r"[\w.-]+", log_text)
    log_tokens = set(raw_tokens)
    log_tokens.update(t.rstrip(".") for t in raw_tokens if t.endswith("."))

    mismatches = []
    for entry in changed:
        path = entry["path"]
        if not path.endswith(".md"):
            continue
        basename = os.path.basename(path)
        if basename == "log.md":
            continue
        if basename not in log_tokens:
            mismatches.append({
                "file": path, "kind": entry["kind"],
                "detail": f"changed on disk ({entry['kind']}) but '{basename}' not mentioned in log.md",
            })

    return {"skipped": False, "mismatches": mismatches}


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    result = run(root)
    print(json.dumps(result, indent=2))
    if result.get("skipped"):
        return 0
    return 1 if result.get("mismatches") or result.get("error") else 0


if __name__ == "__main__":
    sys.exit(main())
