#!/usr/bin/env python3
"""Validate check (PRD §5.1, protocol §1 step 12).

- Frontmatter parses on every content file.
- `type` present on every content file (index.md and log.md are exempt — per spec,
  index.md takes no frontmatter at all, and no real log.md in this project's own
  bundles carries any either).
- `index.md` has no frontmatter.
- All `index.md` links resolve (relative to index.md's directory).
- No leftover two-`---`-block files (unresolved frontmatter collision).
- No unquoted-colon values that this parser tolerates but a real YAML parser won't.
- No misspelled `.okfignore` (e.g. `.okignore`) sitting unread at bundle root.
Known false-positive link types (absolute URLs, code-block paths) are filtered out
by okf_common.extract_links before anything is reported.
"""
import os
import sys
import json

sys.path.insert(0, os.path.dirname(__file__))
from okf_common import (
    find_markdown_files, parse_frontmatter, extract_links, read_text, read_excludes,
    is_excluded, find_ignore_filename_typos, find_unsafe_frontmatter_values,
)

# CLAUDE.md (or an equivalent agent-entry-point doc) is governance pointing at
# the bundle, not bundle content itself — cross-linked, not merged, per protocol
# §1 step 10 — so it gets the same exemption as index.md/log.md, not OKF frontmatter.
EXEMPT_FROM_TYPE = {"index.md", "log.md", "CLAUDE.md"}


def run(root):
    issues = []
    excludes = read_excludes(root)
    md_files = [f for f in find_markdown_files(root) if not is_excluded(f, excludes)]

    for rel in md_files:
        full = os.path.join(root, rel)
        basename = os.path.basename(rel)
        fields, block_count, parse_error = parse_frontmatter(full)

        if basename == "index.md" and block_count > 0:
            issues.append({"file": rel, "check": "index-no-frontmatter",
                            "detail": "index.md must not carry frontmatter"})

        if block_count >= 2:
            issues.append({"file": rel, "check": "frontmatter-collision",
                            "detail": f"{block_count} leading --- blocks found, unresolved collision"})

        if parse_error:
            issues.append({"file": rel, "check": "frontmatter-parse-error", "detail": parse_error})

        for lineno, key in find_unsafe_frontmatter_values(full):
            issues.append({"file": rel, "check": "unquoted-colon-in-value",
                            "detail": f"line {lineno}: `{key}` value contains an unquoted "
                                      f"colon — this parser accepts it but a real YAML "
                                      f"parser will not; wrap the value in quotes"})

        if basename not in EXEMPT_FROM_TYPE and block_count < 2:
            if block_count == 0:
                issues.append({"file": rel, "check": "missing-frontmatter",
                                "detail": "no frontmatter block found"})
            elif "type" not in fields:
                issues.append({"file": rel, "check": "missing-type",
                                "detail": "frontmatter present but no `type` field"})

    for typo in find_ignore_filename_typos(root):
        issues.append({"file": typo, "check": "ignore-filename-typo",
                        "detail": f"'{typo}' at bundle root looks like a misspelled "
                                  f".okfignore — the checks only ever read '.okfignore' "
                                  f"exactly, so entries in this file are silently ignored"})

    index_path = os.path.join(root, "index.md")
    if os.path.isfile(index_path):
        text = read_text(index_path)
        for link in extract_links(text):
            target = os.path.normpath(os.path.join(root, link))
            if not os.path.isfile(target):
                issues.append({"file": "index.md", "check": "dangling-link",
                                "detail": f"link target does not resolve: {link}"})
    else:
        issues.append({"file": "index.md", "check": "missing-index", "detail": "no index.md at root"})

    return issues


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    issues = run(root)
    print(json.dumps({"issues": issues, "pass": len(issues) == 0}, indent=2))
    return 0 if not issues else 1


if __name__ == "__main__":
    sys.exit(main())
