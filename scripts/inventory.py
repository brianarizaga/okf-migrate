#!/usr/bin/env python3
"""Inventory check (PRD §5.1, protocol §1 step 2).

File counts by extension/directory, total size, interlink count, existing-frontmatter
presence — computed from the filesystem, not hand-summed. Read-only; always exits 0.
"""
import os
import sys
import json
from collections import Counter

sys.path.insert(0, os.path.dirname(__file__))
from okf_common import IGNORE_DIRS, find_markdown_files, parse_frontmatter, extract_links, read_text


def run(root):
    ext_counts = Counter()
    dir_counts = Counter()
    total_size = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        rel_dir = os.path.relpath(dirpath, root)
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            ext = os.path.splitext(fn)[1] or "(none)"
            ext_counts[ext] += 1
            dir_counts[rel_dir] += 1
            try:
                total_size += os.path.getsize(full)
            except OSError:
                pass

    md_files = find_markdown_files(root)
    frontmatter_present = 0
    interlink_count = 0
    for rel in md_files:
        text = read_text(os.path.join(root, rel))
        fields, block_count, _ = parse_frontmatter(os.path.join(root, rel))
        if block_count > 0:
            frontmatter_present += 1
        interlink_count += len(extract_links(text))

    return {
        "root": root,
        "total_files": sum(ext_counts.values()),
        "total_size_bytes": total_size,
        "by_extension": dict(sorted(ext_counts.items())),
        "by_directory": dict(sorted(dir_counts.items())),
        "markdown_files": len(md_files),
        "markdown_with_frontmatter": frontmatter_present,
        "markdown_without_frontmatter": len(md_files) - frontmatter_present,
        "interlink_count": interlink_count,
    }


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    result = run(root)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
