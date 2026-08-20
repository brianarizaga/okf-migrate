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
import init_git
import clean_tree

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


def temp_copy_of_fixture(name):
    # Deliberately NOT temp_git_repo() — init_git.py's fixtures test the
    # not-yet-a-repo branch, so the copy must start with no .git at all.
    tmp = tempfile.mkdtemp(prefix="okf-migrate-test-")
    dst = os.path.join(tmp, "target")
    shutil.copytree(os.path.join(EXAMPLES, name), dst)
    return tmp, dst


def gitignore_lines(root):
    path = os.path.join(root, ".gitignore")
    if not os.path.isfile(path):
        return set()
    with open(path, "r", encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}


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


# --- init-fixture-*: scripts/init_git.py, the clean_tree.py non-repo hand-off ---

def test_init_git_node_tier1():
    tmp, dst = temp_copy_of_fixture("init-fixture-node")
    try:
        result = init_git.run(dst)
        check("init_git.py: init-fixture-node commits", result == {
            "already_git_repo": False, "gitignore_written": True,
            "gitignore_entries_added": ["node_modules/", ".DS_Store"],
            "nested_repos_ignored": [], "committed": True,
        }, result)
        tracked = set(subprocess.run(["git", "-C", dst, "ls-files"], capture_output=True,
                                      text=True, check=True).stdout.split())
        check("init_git.py: init-fixture-node node_modules/ not tracked",
              not any(f.startswith("node_modules/") for f in tracked), tracked)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_init_git_python_tier1_two_names():
    tmp, dst = temp_copy_of_fixture("init-fixture-python")
    try:
        result = init_git.run(dst)
        check("init_git.py: init-fixture-python __pycache__/ + .venv/ both detected",
              set(result["gitignore_entries_added"]) == {"__pycache__/", ".venv/", ".DS_Store"},
              result)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_init_git_mixed_all_cases():
    tmp, dst = temp_copy_of_fixture("init-fixture-mixed")
    try:
        result = init_git.run(dst)
        check("init_git.py: init-fixture-mixed tier1 (multi-depth) + tier2-positive detected",
              set(result["gitignore_entries_added"]) == {"node_modules/", "dist/", ".DS_Store"},
              result)

        tracked = set(subprocess.run(["git", "-C", dst, "ls-files"], capture_output=True,
                                      text=True, check=True).stdout.split())
        check("init_git.py: init-fixture-mixed both node_modules/ (non-root depth) excluded",
              not any("node_modules/" in f for f in tracked), tracked)
        check("init_git.py: init-fixture-mixed dist/ excluded (tier2 positive)",
              not any(f.startswith("dist/") for f in tracked), tracked)
        check("init_git.py: init-fixture-mixed target/ tracked (tier2 negative — no Cargo.toml)",
              "target/README.md" in tracked, tracked)
        check("init_git.py: init-fixture-mixed vendor/ tracked (never auto-ignored)",
              "vendor/somelib/lib.go" in tracked, tracked)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_init_git_none_no_invented_entries():
    tmp, dst = temp_copy_of_fixture("init-fixture-none")
    try:
        result = init_git.run(dst)
        check("init_git.py: init-fixture-none only .DS_Store, nothing invented",
              result["gitignore_entries_added"] == [".DS_Store"] and result["committed"], result)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_init_git_already_repo_is_noop():
    tmp, dst = temp_copy_of_fixture("init-fixture-node")
    try:
        init_git.run(dst)
        before = gitignore_lines(dst)
        result = init_git.run(dst)
        check("init_git.py: already-a-repo second run is a no-op", result == {
            "already_git_repo": True, "gitignore_written": False,
            "gitignore_entries_added": [], "nested_repos_ignored": [], "committed": False,
        }, result)
        check("init_git.py: .gitignore unchanged by the no-op run", gitignore_lines(dst) == before,
              gitignore_lines(dst))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_init_git_preserves_existing_gitignore():
    tmp, dst = temp_copy_of_fixture("init-fixture-node")
    try:
        with open(os.path.join(dst, ".gitignore"), "w", encoding="utf-8") as f:
            f.write("*.log\n")
        init_git.run(dst)
        lines = gitignore_lines(dst)
        check("init_git.py: pre-existing .gitignore content preserved, not clobbered",
              "*.log" in lines and "node_modules/" in lines, lines)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_init_git_nested_repo_excluded():
    # Built at test time rather than shipped as a fixture on disk — committing
    # a literal nested .git into examples/ would recreate the exact gitlink
    # problem being tested, one level up. Found by testing against real,
    # previously-unseen projects: a subdirectory that's itself a git repo (a
    # scaffolded sub-app, a cloned tool) gets folded into the baseline commit
    # as a submodule-style gitlink instead of erroring — silently, with no
    # .gitmodules, so the directory looks tracked but its actual files never
    # land in the commit.
    tmp, dst = temp_copy_of_fixture("init-fixture-node")
    try:
        nested = os.path.join(dst, "vendored-tool")
        os.makedirs(nested)
        with open(os.path.join(nested, "file.txt"), "w", encoding="utf-8") as f:
            f.write("belongs to its own separate repo\n")
        git(["init", "-q"], cwd=nested)
        git(["config", "user.email", "test@example.com"], cwd=nested)
        git(["config", "user.name", "okf-migrate tests"], cwd=nested)
        git(["add", "-A"], cwd=nested)
        git(["commit", "-q", "-m", "nested repo baseline"], cwd=nested)

        result = init_git.run(dst)
        check("init_git.py: nested repo path reported in nested_repos_ignored",
              result["nested_repos_ignored"] == ["vendored-tool"], result)
        check("init_git.py: nested repo path added to .gitignore",
              "vendored-tool/" in gitignore_lines(dst), gitignore_lines(dst))

        tracked = set(subprocess.run(["git", "-C", dst, "ls-files"], capture_output=True,
                                      text=True, check=True).stdout.split())
        check("init_git.py: nested repo never recorded as a gitlink or swept in",
              not any(f.startswith("vendored-tool") for f in tracked), tracked)

        check("clean_tree.py: reports clean even with a nested repo present",
              clean_tree.run(dst) == {"clean": True, "is_git_repo": True, "reason": None},
              clean_tree.run(dst))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_init_git_clean_tree_confirms_after():
    tmp, dst = temp_copy_of_fixture("init-fixture-node")
    try:
        init_git.run(dst)
        result = clean_tree.run(dst)
        check("clean_tree.py: reports clean immediately after init_git.py",
              result == {"clean": True, "is_git_repo": True, "reason": None}, result)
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
        test_init_git_node_tier1,
        test_init_git_python_tier1_two_names,
        test_init_git_mixed_all_cases,
        test_init_git_none_no_invented_entries,
        test_init_git_already_repo_is_noop,
        test_init_git_preserves_existing_gitignore,
        test_init_git_nested_repo_excluded,
        test_init_git_clean_tree_confirms_after,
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
