#!/usr/bin/env python3
"""Sync-check (PRD §5.1, protocol §6 candidate 5 / decision-log "index.md/log.md drift").

Diffs files on disk against files linked from `index.md`:
- orphans: markdown files on disk, not linked from index.md (and not index.md/log.md
  themselves, which are never expected to link to themselves).
- dangling links: linked from index.md, but missing on disk (also caught by
  validate.py's dangling-link check — reported here too since it's the same
  disk-vs-index diff this check exists to make explicit).
"""
import os
import sys
import json

sys.path.insert(0, os.path.dirname(__file__))
from okf_common import find_markdown_files, extract_links, read_text, read_excludes, is_excluded

# CLAUDE.md is governance pointing at the bundle, not bundle content — never
# expected to be linked from index.md itself (validate.py exempts it the same way).
SELF_EXEMPT = {"index.md", "log.md", "CLAUDE.md"}


def run(root):
    index_path = os.path.join(root, "index.md")
    if not os.path.isfile(index_path):
        return {"error": "no index.md at root", "orphans": [], "dangling_links": []}

    excludes = read_excludes(root)
    text = read_text(index_path)
    linked = set()
    dangling = []
    for link in extract_links(text):
        target = os.path.normpath(os.path.join(root, link))
        if os.path.isfile(target):
            linked.add(os.path.relpath(target, root))
        else:
            dangling.append(link)

    md_files = find_markdown_files(root)
    orphans = [
        rel for rel in md_files
        if os.path.basename(rel) not in SELF_EXEMPT
        and rel not in linked
        and not is_excluded(rel, excludes)
    ]

    return {"orphans": sorted(orphans), "dangling_links": sorted(dangling)}


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    result = run(root)
    print(json.dumps(result, indent=2))
    has_issues = bool(result.get("orphans") or result.get("dangling_links") or result.get("error"))
    return 1 if has_issues else 0


if __name__ == "__main__":
    sys.exit(main())
