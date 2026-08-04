#!/usr/bin/env python3
"""Scale flag (PRD §5.4) — informational, non-blocking warning when the corpus
exceeds the best-practices doc's validated working range (sub-100 files, flat
index-first loading — protocol/okf-best-practices-doc.md §2). Never fails; past
this point is unvalidated, not known-broken, so this recommends smaller batches
or extra review rather than refusing to run.
"""
import os
import sys
import json
import argparse

sys.path.insert(0, os.path.dirname(__file__))
from okf_common import find_markdown_files

DEFAULT_THRESHOLD = 100


def run(root, threshold=DEFAULT_THRESHOLD):
    count = len(find_markdown_files(root))
    flag = count > threshold
    return {
        "markdown_file_count": count,
        "threshold": threshold,
        "flag": flag,
        "note": (
            f"{count} markdown files exceeds the validated sub-{threshold}-file working range "
            "for flat index-first loading — consider smaller batches or extra review."
            if flag else None
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD)
    args = parser.parse_args()
    result = run(args.root, args.threshold)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
