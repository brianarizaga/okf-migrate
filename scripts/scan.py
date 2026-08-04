#!/usr/bin/env python3
"""Scan (PRD §5.1, §5.2 step 3) — the UC2 recommender's mechanical half.

Reads manifest files, route/entry-point candidates, data/schema signals, existing
markdown docs, and the README, and reports what it found. Does NOT propose starter
files or generate content itself — that mapping (signal → recommended `ref-*.md`)
is a judgment/Skill step (SKILL.md Step 5), per PRD's own "not full content —
content generation stays a judgment/Skill step" note on this check. This script
only answers "what's here", not "what should exist".
"""
import os
import sys
import json

sys.path.insert(0, os.path.dirname(__file__))
from okf_common import find_markdown_files, read_text

IGNORE_DIRS = {
    ".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build",
    ".next", "target", ".mypy_cache", "vendor",
}

MANIFEST_FILES = {
    "package.json", "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod",
    "Gemfile", "composer.json", "pom.xml", "build.gradle",
}

ROUTE_DIR_NAMES = {"routes", "controllers", "api", "handlers", "endpoints", "resolvers"}
CLIENT_DIR_NAMES = {"client", "frontend", "web", "www"}
ENTRYPOINT_BASENAMES = {
    "index.js", "index.ts", "main.py", "app.py", "server.js", "server.ts", "main.go",
}

SCHEMA_EXTENSIONS = {".sql", ".prisma"}
SCHEMA_DIR_NAMES = {"migrations", "models"}
DB_FILE_EXTENSIONS = {".db", ".sqlite", ".sqlite3"}


def scan(root):
    manifests = []
    route_candidates = []
    schema_candidates = []
    all_files = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        rel_dir = os.path.relpath(dirpath, root)
        dir_parts = set(rel_dir.split(os.sep)) if rel_dir != "." else set()

        for fn in filenames:
            rel = os.path.normpath(os.path.join(rel_dir, fn)) if rel_dir != "." else fn
            all_files.append(rel)

            if fn in MANIFEST_FILES:
                manifests.append(rel)

            ext = os.path.splitext(fn)[1]
            # "api"/"routes" under a client-side source tree (client/src/api/...) is a frontend
            # API-wrapper convention, not a server route definition — confirmed as a false-positive
            # class on Phase 8's dogfood run against a real client+server split repo.
            if (dir_parts & ROUTE_DIR_NAMES or fn in ENTRYPOINT_BASENAMES) and not (dir_parts & CLIENT_DIR_NAMES):
                route_candidates.append(rel)

            if ext in SCHEMA_EXTENSIONS or ext in DB_FILE_EXTENSIONS or dir_parts & SCHEMA_DIR_NAMES:
                schema_candidates.append(rel)

    md_files = find_markdown_files(root)
    readme_path = os.path.join(root, "README.md")
    readme_excerpt = None
    if os.path.isfile(readme_path):
        lines = read_text(readme_path).splitlines()
        readme_excerpt = "\n".join(lines[:10])

    return {
        "root": root,
        "manifests": sorted(manifests),
        "route_candidates": sorted(set(route_candidates)),
        "schema_candidates": sorted(set(schema_candidates)),
        "existing_markdown_files": md_files,
        "readme_excerpt": readme_excerpt,
        "total_files_scanned": len(all_files),
    }


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    result = scan(root)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
