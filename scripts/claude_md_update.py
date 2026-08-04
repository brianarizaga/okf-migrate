#!/usr/bin/env python3
"""CLAUDE.md updater (PRD §5.3, Phase 7).

Installs or updates a marker-delimited block in the target project's CLAUDE.md
(or equivalent agent-entry-point doc) containing:
- the index.md-first orientation line
- the index.md/log.md-together instruction, with the protocol §5 trigger list
  (file moves between active/archive, status materially changes, new file
  created, consolidation decided, description rewritten because it was wrong)
- the enforcement line: which mechanical check re-verifies this, and how to
  re-run it (Skill's maintenance/UC3 mode, or a pre-commit hook if wanted)

Idempotent: the block is delimited by HTML comment markers so a second run
replaces it in place rather than duplicating it. If CLAUDE.md doesn't exist
yet, it's created with just this block. If it exists without the markers, the
block is appended (cross-linked, not merged into unrelated existing content,
per Step 4.15's own note) rather than assumed to be the whole file.

CLAUDE.md itself is exempt from validate.py's frontmatter/type checks by name
(Step 2) — this script never adds any.
"""
import os
import re
import sys
import json
import argparse

START = "<!-- okf-migrate:claude-md-block:start -->"
END = "<!-- okf-migrate:claude-md-block:end -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END) + r"\n?", re.DOTALL)


def build_block(index_name="index.md", log_name="log.md"):
    return (
        f"{START}\n"
        f"## OKF bundle\n\n"
        f"`{index_name}` is the root index for this project's OKF-curated docs — check it first "
        f"to orient before doing any work.\n\n"
        f"Whenever you add, move, or archive a file covered by `{index_name}`, update both "
        f"`{index_name}` (so it's findable) and `{log_name}` (so there's a dated record) in the "
        f"same pass — not just one. These files are tracked independently and do not sync with "
        f"each other. Update both when: a file moves between active/archive, a file's status "
        f"materially changes, a new file is created, a consolidation is decided, or a file's "
        f"description is rewritten because it was wrong.\n\n"
        f"To re-verify this bundle is in sync (index links resolve, no orphans, no undocumented "
        f"drift): invoke the okf-migrate Skill in maintenance mode (UC3), which re-runs its full "
        f"check (`scripts/full_check.py`), or wire that same check into a pre-commit hook if this "
        f"project wants it enforced automatically.\n"
        f"{END}\n"
    )


def run(root, index_name="index.md", log_name="log.md", entry_point="CLAUDE.md"):
    path = os.path.join(root, entry_point)
    block = build_block(index_name, log_name)

    if not os.path.isfile(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(block)
        return {"action": "created", "path": entry_point}

    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    if BLOCK_RE.search(text):
        new_text = BLOCK_RE.sub(block, text)
        action = "updated"
    else:
        sep = "" if text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
        new_text = text + sep + block
        action = "appended"

    if new_text != text:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_text)

    return {"action": action, "path": entry_point}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--index-name", default="index.md")
    parser.add_argument("--log-name", default="log.md")
    parser.add_argument("--entry-point", default="CLAUDE.md")
    args = parser.parse_args()
    result = run(args.root, args.index_name, args.log_name, args.entry_point)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
