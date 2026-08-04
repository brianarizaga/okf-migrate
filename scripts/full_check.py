#!/usr/bin/env python3
"""Full check (PRD §5.1) — runs inventory, validate, sync-check, staleness, and
log-check together, with a clear pass/fail summary and a non-zero exit on any
blocking failure. Inventory is informational (never fails); log-check is
non-blocking when skipped (no git repo) but blocking on real mismatches.
"""
import os
import sys
import json
import argparse

sys.path.insert(0, os.path.dirname(__file__))
import inventory
import validate
import sync_check
import staleness
import log_check


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--staleness-threshold-days", type=int, default=180)
    args = parser.parse_args()
    root = args.root

    inv = inventory.run(root)
    val_issues = validate.run(root)
    sync = sync_check.run(root)
    from datetime import datetime, timezone
    stale = staleness.run(root, args.staleness_threshold_days, datetime.now(timezone.utc))
    log = log_check.run(root)

    failures = []
    if val_issues:
        failures.append(f"validate: {len(val_issues)} issue(s)")
    if sync.get("error"):
        failures.append(f"sync-check: {sync['error']}")
    elif sync.get("orphans") or sync.get("dangling_links"):
        failures.append(
            f"sync-check: {len(sync.get('orphans', []))} orphan(s), "
            f"{len(sync.get('dangling_links', []))} dangling link(s)"
        )
    if stale.get("stale"):
        failures.append(f"staleness: {len(stale['stale'])} stale file(s)")
    if not log.get("skipped"):
        if log.get("error"):
            failures.append(f"log-check: {log['error']}")
        elif log.get("mismatches"):
            failures.append(f"log-check: {len(log['mismatches'])} mismatch(es)")

    result = {
        "root": root,
        "inventory": inv,
        "validate": {"issues": val_issues},
        "sync_check": sync,
        "staleness": stale,
        "log_check": log,
        "pass": not failures,
        "failures": failures,
    }
    print(json.dumps(result, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
