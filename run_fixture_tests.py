#!/usr/bin/env python3
"""Fixture-based regression tests for the mechanical checks in `scripts/` —
dependency-free, plain assertions, no pytest/unittest (the skill itself ships
with zero third-party dependencies, and that constraint applies to this test
runner too).

This is a maintainer-only dev script: nothing in `SKILL.md` or `scripts/`
invokes it, and installing the skill (copying this whole folder into
`.claude/skills/`) never requires running it. It tests the fixtures shipped
in `examples/`, which are intentionally dual-purpose — user-facing "try it
first" material (see README.md) and this script's own regression data (see
CONTRIBUTING.md).

Run this after touching any script in `scripts/` or any fixture in
`examples/`: it replaces manually re-running each check by hand and eyeballing
JSON output with a single command that asserts the *exact* expected result and
fails loudly on any drift — including a regression, not just a missed new case.

Usage: python3 run_fixture_tests.py
"""
import os
import sys
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "scripts")
EXAMPLES = os.path.join(HERE, "examples")

sys.path.insert(0, SCRIPTS)
import validate
import sync_check
import staleness
import log_check

failures = []


def check(name, condition, detail=None):
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}")
    if not condition:
        failures.append(name)
        if detail is not None:
            print(f"       {detail}")


def git(args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def temp_git_repo():
    tmp = tempfile.mkdtemp(prefix="okf-migrate-test-")
    git(["init", "-q"], cwd=tmp)
    git(["config", "user.email", "test@example.com"], cwd=tmp)
    git(["config", "user.name", "okf-migrate tests"], cwd=tmp)
    return tmp


# --- checks-fixture: purpose-built, one planted problem per mechanical check ---

def test_checks_fixture_validate():
    fixture = os.path.join(EXAMPLES, "checks-fixture")
    got = {(i["file"], i["check"]) for i in validate.run(fixture)}
    expected = {
        ("doc-d.md", "missing-type"),
        ("doc-f.md", "frontmatter-collision"),
        ("doc-h.md", "unquoted-colon-in-value"),
        (".okignore", "ignore-filename-typo"),
        ("index.md", "dangling-link"),
    }
    check("validate.py: checks-fixture exact issue set", got == expected, f"got {got}")


def test_checks_fixture_sync_check():
    fixture = os.path.join(EXAMPLES, "checks-fixture")
    result = sync_check.run(fixture)
    check("sync_check.py: checks-fixture orphan", result.get("orphans") == ["doc-c.md"], result)
    check("sync_check.py: checks-fixture dangling link",
          result.get("dangling_links") == ["doc-missing.md"], result)


def test_checks_fixture_staleness():
    fixture = os.path.join(EXAMPLES, "checks-fixture")
    result = staleness.run(fixture, 180, datetime.now(timezone.utc))
    stale_files = {s["file"] for s in result.get("stale", [])}
    check("staleness.py: checks-fixture stale file", stale_files == {"doc-e.md"}, stale_files)


def test_checks_fixture_log_check():
    fixture = os.path.join(EXAMPLES, "checks-fixture")
    tmp = temp_git_repo()
    try:
        dst = os.path.join(tmp, "bundle")
        shutil.copytree(fixture, dst)
        # Commit everything except doc-g.md, which stays untracked to simulate
        # the fixture's planted "changed but never logged" case.
        os.remove(os.path.join(dst, "doc-g.md"))
        git(["add", "-A"], cwd=tmp)
        git(["commit", "-q", "-m", "baseline"], cwd=tmp)
        shutil.copy(os.path.join(fixture, "doc-g.md"), os.path.join(dst, "doc-g.md"))

        result = log_check.run(dst)
        mismatched = {m["file"] for m in result.get("mismatches", [])}
        check("log_check.py: checks-fixture planted mismatch (doc-g.md only)",
              mismatched == {"doc-g.md"}, mismatched)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_log_check_trailing_period_regression():
    # Real bug found live: `[\w.-]+` swallows a sentence-ending period right
    # after a filename, so "...ref-api.md." tokenizes as "ref-api.md." — a
    # different token from "ref-api.md" — producing a false-positive mismatch
    # for a file genuinely mentioned in log.md. Fixed in log_check.py by also
    # adding the period-stripped form of any trailing-dot token.
    tmp = temp_git_repo()
    try:
        with open(os.path.join(tmp, "log.md"), "w", encoding="utf-8") as f:
            f.write("## 2026-01-01\nAdded roadmap.md and ref-api.md.\n")
        git(["add", "-A"], cwd=tmp)
        git(["commit", "-q", "-m", "baseline"], cwd=tmp)

        with open(os.path.join(tmp, "ref-api.md"), "w", encoding="utf-8") as f:
            f.write("---\ntype: Reference\n---\n\n# API\n")

        result = log_check.run(tmp)
        check("log_check.py: trailing period after filename is not a false positive",
              result.get("mismatches") == [], result)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# --- uc3-maintenance: Step 6 UC3 workflow fixture ---

def test_uc3_maintenance_orphan():
    fixture = os.path.join(EXAMPLES, "uc3-maintenance")
    result = sync_check.run(fixture)
    check("sync_check.py: uc3-maintenance planted orphan (notes-scratch.md)",
          result.get("orphans") == ["notes-scratch.md"] and result.get("dangling_links") == [],
          result)


def test_uc3_maintenance_log_check_drift():
    # Mirrors SKILL.md's "Try it first" walkthrough: commit the clean baseline,
    # then move guide-onboarding.md -> reference/onboarding.md, fix the index.md
    # link, but leave log.md untouched — full_check should report exactly two
    # new log_check mismatches (the renamed file, and index.md itself for its
    # now-unlogged link edit).
    fixture = os.path.join(EXAMPLES, "uc3-maintenance")
    tmp = temp_git_repo()
    try:
        dst = os.path.join(tmp, "bundle")
        shutil.copytree(fixture, dst)
        git(["add", "-A"], cwd=tmp)
        git(["commit", "-q", "-m", "baseline"], cwd=tmp)

        os.makedirs(os.path.join(dst, "reference"), exist_ok=True)
        shutil.move(
            os.path.join(dst, "guide-onboarding.md"),
            os.path.join(dst, "reference", "onboarding.md"),
        )
        index_path = os.path.join(dst, "index.md")
        with open(index_path, "r", encoding="utf-8") as f:
            text = f.read()
        text = text.replace("guide-onboarding.md", "reference/onboarding.md")
        with open(index_path, "w", encoding="utf-8") as f:
            f.write(text)

        result = log_check.run(dst)
        mismatched = {m["file"] for m in result.get("mismatches", [])}
        check("log_check.py: uc3-maintenance unlogged move+link-edit drift",
              mismatched == {"reference/onboarding.md", "index.md"}, mismatched)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    tests = [
        test_checks_fixture_validate,
        test_checks_fixture_sync_check,
        test_checks_fixture_staleness,
        test_checks_fixture_log_check,
        test_log_check_trailing_period_regression,
        test_uc3_maintenance_orphan,
        test_uc3_maintenance_log_check_drift,
    ]
    for t in tests:
        t()

    print()
    if failures:
        print(f"{len(failures)}/{len(tests)} test(s) failed: {', '.join(failures)}")
        return 1
    print(f"All {len(tests)} tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
