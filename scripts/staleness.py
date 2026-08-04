#!/usr/bin/env python3
"""Staleness check (PRD §5.1, protocol §6 candidate 6).

Flags content files whose frontmatter `timestamp` exceeds a configurable threshold
(default 180 days). index.md/log.md are exempt (no frontmatter, see validate.py).
Files with no `timestamp` field or an unparseable one are reported separately —
that's a validate.py-shaped problem, not a staleness verdict, so it isn't silently
counted as "not stale."
"""
import os
import sys
import json
import argparse
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))
from okf_common import find_markdown_files, parse_frontmatter, read_excludes, is_excluded

EXEMPT = {"index.md", "log.md", "CLAUDE.md"}


def parse_timestamp(value):
    if not isinstance(value, str):
        return None
    v = value.strip().rstrip("Z")
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(v, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def run(root, threshold_days, as_of):
    stale = []
    unparseable = []
    excludes = read_excludes(root)
    for rel in find_markdown_files(root):
        if os.path.basename(rel) in EXEMPT or is_excluded(rel, excludes):
            continue
        fields, block_count, _ = parse_frontmatter(os.path.join(root, rel))
        if block_count == 0:
            continue
        raw = fields.get("timestamp")
        if raw is None:
            unparseable.append({"file": rel, "detail": "no timestamp field"})
            continue
        ts = parse_timestamp(raw)
        if ts is None:
            unparseable.append({"file": rel, "detail": f"unparseable timestamp: {raw!r}"})
            continue
        age_days = (as_of - ts).days
        if age_days > threshold_days:
            stale.append({"file": rel, "timestamp": raw, "age_days": age_days})

    return {"stale": stale, "unparseable_timestamps": unparseable, "threshold_days": threshold_days}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--threshold-days", type=int, default=180)
    parser.add_argument("--as-of", default=None, help="ISO date to treat as 'today' (for testing)")
    args = parser.parse_args()

    as_of = parse_timestamp(args.as_of) if args.as_of else datetime.now(timezone.utc)
    result = run(args.root, args.threshold_days, as_of)
    print(json.dumps(result, indent=2))
    return 1 if result["stale"] else 0


if __name__ == "__main__":
    sys.exit(main())
