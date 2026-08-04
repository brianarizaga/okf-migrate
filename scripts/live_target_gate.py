#!/usr/bin/env python3
"""Live-target migration gate precheck (PRD §5.4, protocol §14) — the case of
migrating a bundle into a live/shared target rather than a standalone working
copy. This script does not perform or authorize the write: the actual gate is
a conversational checkpoint (SKILL.md's Step 3) that names the specific write
(which files, which target directory) and requires explicit confirmation before
it proceeds — a generic "yes" is not enough. This script only verifies the one
mechanical precondition that confirmation depends on — that a claimed backup
actually exists on disk and actually contains something — so the checkpoint
isn't resting on an unverified claim.
"""
import os
import sys
import json


def run(target_dir, backup_path):
    problems = []
    if not os.path.isdir(target_dir):
        problems.append(f"target directory does not exist: {target_dir}")
    if not os.path.isdir(backup_path):
        problems.append(f"backup path does not exist or is not a directory: {backup_path}")
    else:
        has_entries = any(os.scandir(backup_path))
        if not has_entries:
            problems.append(f"backup path exists but is empty: {backup_path}")
    if os.path.isdir(target_dir) and os.path.isdir(backup_path):
        if os.path.abspath(target_dir) == os.path.abspath(backup_path):
            problems.append("backup path is the same as the target directory — not a real backup")

    return {
        "ok": not problems,
        "problems": problems,
        "target_dir": target_dir,
        "backup_path": backup_path,
    }


def main():
    if len(sys.argv) < 3:
        print(json.dumps({
            "ok": False,
            "problems": ["usage: live_target_gate.py <target_dir> <backup_path>"],
        }, indent=2))
        return 1
    result = run(sys.argv[1], sys.argv[2])
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
