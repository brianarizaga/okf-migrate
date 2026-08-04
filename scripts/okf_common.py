"""Shared helpers for the okf-migrate mechanical checks (Phase 2).

No third-party dependencies (not even PyYAML) — per Phase 0's decision to assume
nothing beyond a standard python3 runtime. Frontmatter parsing here only needs to
handle the flat key: value / simple list shape the OKF spec actually uses, not
arbitrary YAML.
"""
import os
import re

FRONTMATTER_DELIM = "---"
MD_EXT = ".md"

# Dependency/build directories no OKF content ever lives in — walking into them
# is at best noise and at worst a crash (e.g. a broken symlink under
# node_modules/.bin). Kept in sync with scan.py's IGNORE_DIRS.
IGNORE_DIRS = {
    ".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build",
    ".next", "target", ".mypy_cache", "vendor",
}


def find_markdown_files(root):
    """Return sorted relative paths of all .md files under root, excluding
    dependency/build directories (see IGNORE_DIRS)."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for fn in filenames:
            if fn.endswith(MD_EXT):
                full = os.path.join(dirpath, fn)
                out.append(os.path.relpath(full, root))
    return sorted(out)


def split_frontmatter_blocks(text):
    """Return a list of raw frontmatter block strings found at the top of the file.

    A well-formed file has exactly one block: `---\\n...\\n---\\n`. A file with an
    unresolved frontmatter collision has a second `---`-delimited block immediately
    following the first, before any real content — this returns however many such
    leading blocks are found so callers can flag >1.
    """
    lines = text.splitlines()
    blocks = []
    i = 0
    while i < len(lines) and lines[i].strip() == "":
        i += 1
    while i < len(lines) and lines[i].strip() == FRONTMATTER_DELIM:
        start = i + 1
        j = start
        closed = False
        while j < len(lines):
            if lines[j].strip() == FRONTMATTER_DELIM:
                closed = True
                break
            j += 1
        if not closed:
            break
        blocks.append("\n".join(lines[start:j]))
        i = j + 1
    return blocks


def parse_frontmatter(path):
    """Parse a file's leading frontmatter block(s).

    Returns (fields, block_count, error) where:
    - fields: dict of parsed keys from the FIRST block (flat key: value, and
      simple `[a, b, c]` list values), or {} if no block/parse failure.
    - block_count: how many leading `---`-delimited blocks were found (0, 1, 2+).
    - error: a string describing a parse problem, or None.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        return {}, 0, f"could not read file: {e}"

    blocks = split_frontmatter_blocks(text)
    if not blocks:
        return {}, 0, None

    fields = {}
    error = None
    for lineno, line in enumerate(blocks[0].splitlines(), start=1):
        if not line.strip() or line.strip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not m:
            error = f"unparseable frontmatter line {lineno}: {line!r}"
            continue
        key, value = m.group(1), m.group(2).strip()
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            value = [v.strip() for v in inner.split(",")] if inner else []
        fields[key] = value

    return fields, len(blocks), error


LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)


def extract_links(text):
    """Extract markdown link targets from text, excluding fenced-code-block contents
    and absolute URLs (known false positives per protocol §1 step 12)."""
    text_no_code = CODE_FENCE_RE.sub("", text)
    links = []
    for m in LINK_RE.finditer(text_no_code):
        target = m.group(1).strip()
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        target = target.split("#", 1)[0]
        if target:
            links.append(target)
    return links


def read_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def read_excludes(root):
    """Read `.okfignore` at root, if present: one relative path per line
    (a file or a directory prefix), blank lines and `#`-comments ignored.

    Exists for the Exclude category's "Inert" sub-case (protocol §2): an Inert
    exclusion deliberately gets no line in index.md ("safe to genuinely forget"),
    unlike the "Active, out-of-band" sub-case which does. Without this file, the
    mechanical checks have no way to tell "correctly excluded" apart from
    "orphaned by mistake" for a markdown file that isn't linked anywhere on
    purpose — found empirically running the Phase 4 UC1 workflow against a real
    Exclude case, not anticipated when Phase 2's checks were first built.
    """
    path = os.path.join(root, ".okfignore")
    if not os.path.isfile(path):
        return set()
    excludes = set()
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            excludes.add(line.rstrip("/"))
    return excludes


IGNORE_FILENAME_TYPOS = {
    ".okignore", ".ok-ignore", ".ok_ignore", ".okfignore.txt", ".okfignore.md", "okfignore",
}


def find_ignore_filename_typos(root):
    """Return any root-level filenames that look like a misspelled `.okfignore`.

    Found live on a real UC1 run: the agent wrote `.okignore` (dropped the `f`)
    instead of `.okfignore`. Nothing errors — `read_excludes` just never sees it,
    so every "Inert" exclusion silently falls through as an unflagged orphan or
    missing-frontmatter issue instead. Since that failure mode is silent by
    construction, it needs its own explicit check rather than relying on the
    orphan/missing-frontmatter checks to surface it indirectly.
    """
    try:
        entries = os.listdir(root)
    except OSError:
        return []
    return sorted(name for name in entries if name in IGNORE_FILENAME_TYPOS)


def find_unsafe_frontmatter_values(path):
    """Flag frontmatter scalar values that this file's own lenient parser accepts
    but a real YAML parser downstream will not.

    `parse_frontmatter` above matches `key:\\s*(.*)$` and treats the rest of the
    line as the value verbatim, colons and all — so it never itself trips on a
    value like `description: Final deliverable: participant profiles`. A real
    YAML loader does: an unquoted scalar containing `": "` (or ending in `:`)
    reads as the start of a nested mapping and fails to parse. Found live on a
    UC1 run where a `description` value with a bare colon parsed fine through
    this project's own checks but broke a downstream YAML consumer. Returns a
    list of (lineno, key) needing to be quoted.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return []
    blocks = split_frontmatter_blocks(text)
    if not blocks:
        return []
    issues = []
    for lineno, line in enumerate(blocks[0].splitlines(), start=1):
        if not line.strip() or line.strip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not m:
            continue
        key, value = m.group(1), m.group(2).strip()
        if not value or (value.startswith("[") and value.endswith("]")):
            continue
        if (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            continue
        if ": " in value or value.endswith(":"):
            issues.append((lineno, key))
    return issues


def is_excluded(rel_path, excludes):
    rel_path = rel_path.replace(os.sep, "/")
    for ex in excludes:
        if rel_path == ex or rel_path.startswith(ex + "/"):
            return True
    return False
