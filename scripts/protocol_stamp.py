#!/usr/bin/env python3
"""Protocol-version stamp (PRD §5.4) — metadata only, no version-tracking system.

The protocol doc itself doesn't maintain a version number, only a `timestamp`
frontmatter field (its own most-recent-revision marker) — so that's what gets
recorded here as a stand-in "version". PROTOCOL_VERSION is a constant, not a
live read of some other project's file: this skill folder is meant to be copied
standalone (Phase 9), so it can't assume `okf-migration-protocol.md` exists at
any particular relative path on a machine it's copied to. Bump the constant by
hand when this skill is deliberately rebuilt against a materially changed
protocol revision.

Writes a single trailing HTML comment line into the target's index.md (never
frontmatter — validate.py requires index.md to have none). Idempotent: re-running
replaces the existing stamp line in place rather than duplicating it.
"""
import os
import re
import sys
import json
import argparse
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))
from okf_common import read_text

PROTOCOL_VERSION = "2026-07-02T00:00:00Z"
STAMP_RE = re.compile(r"<!-- okf-migrate: built against protocol v.*? -->\n?")


def run(root, as_of=None, protocol_version=PROTOCOL_VERSION):
    index_path = os.path.join(root, "index.md")
    if not os.path.isfile(index_path):
        return {"error": "no index.md at root", "stamped": False}

    date = (as_of or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    stamp = f"<!-- okf-migrate: built against protocol v{protocol_version} on {date} -->\n"

    text = read_text(index_path)
    if STAMP_RE.search(text):
        new_text = STAMP_RE.sub(stamp, text)
    else:
        sep = "" if text.endswith("\n") else "\n"
        new_text = text + sep + stamp

    with open(index_path, "w", encoding="utf-8") as f:
        f.write(new_text)

    return {"stamped": True, "protocol_version": protocol_version, "date": date}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    args = parser.parse_args()
    result = run(args.root)
    print(json.dumps(result, indent=2))
    return 0 if not result.get("error") else 1


if __name__ == "__main__":
    sys.exit(main())
