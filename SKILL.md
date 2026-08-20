---
name: okf-migrate
description: Use this skill when a project's documentation needs OKF (Open Knowledge Format) structure — an existing markdown corpus that's never been curated, a codebase with no docs at all, or an existing OKF bundle that needs a drift/maintenance check. Orchestrates the full migration protocol (inventory, curation, ground-truth checks, index/log build, eval gate) or a lightweight consistency check, pausing at judgment checkpoints rather than deciding them silently. Triggers on requests like "set up OKF for this project", "curate these docs", "turn this into an OKF bundle", "check our docs for drift", or the literal "/okf-migrate".
version: 0.9.0
---

# okf-migrate

Orchestrates an OKF (Open Knowledge Format) migration protocol end to end, inside a single Claude
Code session. No separate install, no published package — this skill folder (plus its bundled
`scripts/`) is the entire artifact.

Mode detection, the mechanical checks, the safety gates, the UC1/UC2/UC3 workflows, and the
CLAUDE.md updater below are all real and load-bearing — each has been run against real,
previously-unseen, full-scale material (a 50+ file raw doc corpus, a real full-stack app with its
docs stripped, and a deliberately-introduced drift case), not just small fixtures, and the gaps
those runs found are fixed directly into the steps below rather than left as known issues.

## Step 1 — Detect mode

Before doing anything else, inspect the target project root and classify it into exactly one of
three modes. If the signals conflict or are too sparse to call confidently, **ask the user which
mode applies rather than guessing** — a wrong guess here sends the rest of the workflow down the
wrong path.

An optional freeform argument to this skill (e.g. `/okf-migrate maintenance`) forces a mode
directly and skips detection — use this path first if the argument is present and names one of
the three modes below (`existing`/`curate` → UC1, `scan`/`init` → UC2, `maintenance`/`check` → UC3).

### Signals to check (in this order)

1. **UC3 — existing OKF bundle (maintenance mode).** Root has both an `index.md` and a `log.md`,
   and `index.md` reads as a curated index (links to other files in the project, organized under
   headings) rather than a generic README. This is the strongest, least ambiguous signal — an OKF
   bundle names itself this way. If present, this is UC3; stop checking further signals.
2. **UC2 — codebase, no knowledge base.** No root `index.md`/`log.md` pair, and markdown files
   outside of a bare `README.md` are absent or number only a handful of short, ad hoc notes — but
   the project has clear codebase signals: a manifest file (`package.json`, `pyproject.toml`,
   `Cargo.toml`, `go.mod`, etc.), source directories, or recognizable entry points/routes. Nothing
   to curate because there's nothing substantial written yet — this is a gap-fill case, not a
   curation case.
3. **UC1 — existing markdown corpus, no OKF structure.** No root `index.md`/`log.md` pair, but a
   real body of markdown content exists (more than a handful of files, or a smaller number of
   clearly substantial docs — plans, specs, decision records) that has never been through curation.

### Ambiguous cases — ask, don't guess

- A project with both a real docs corpus *and* a live codebase but no `index.md`/`log.md`: this is
  still UC1 (the corpus is what gets curated; the codebase is what ground-truth-checks it), but if
  the docs are thin enough that it's unclear whether they're "a corpus" or "a few scattered notes,"
  ask.
- A project with an `index.md` but no `log.md` (or vice versa): don't assume UC3. This could be a
  partially-started bundle or an unrelated file that happens to be named `index.md`. Ask.
- Fewer than ~3 markdown files total, no manifest file, no clear codebase: ask what the project
  actually is before picking UC1 vs UC2 — there isn't enough signal either way.

### Output of this step

State the detected mode and the specific signal(s) that produced it (e.g. "UC1: found 14 markdown
files including `plan-*.md` and `decision-log.md`, no root `index.md`/`log.md` pair") — not just
the mode name. If asking, state what's ambiguous and what each mode would mean for what happens
next — every judgment checkpoint in this skill should state what it needs a decision on and why,
never just present a question in isolation.

Once the mode is determined (or confirmed by the user), continue into the matching workflow: Step 4
for UC1, Step 5 for UC2, Step 6 for UC3.

## Step 2 — Mechanical checks

Seven standalone scripts in `scripts/`, runnable directly with `python3` against any target
directory (no dependencies beyond the standard library, by design — a project this skill runs
against shouldn't need to `pip install` anything first). Each prints a JSON report and exits
non-zero on any blocking finding:

- `python3 scripts/inventory.py <path>` — file counts by extension/directory, total size,
  interlink count, frontmatter presence. Informational only, always exits 0.
- `python3 scripts/scan.py <path>` — UC2 only. Reads manifest files, route/entry-point candidates
  (by directory name — `routes/`, `controllers/`, `api/`, `handlers/`, `endpoints/`,
  `resolvers/` — or common entrypoint basenames), data/schema signals (`.sql`/`.prisma` files,
  `migrations/`/`models/` directories, `.db`/`.sqlite`/`.sqlite3` files), existing markdown files,
  and a README excerpt. Reports what's there; does not propose starter files itself — that mapping
  is Step 5's job, not this script's. Informational only, always exits 0.
- `python3 scripts/validate.py <path>` — frontmatter parses; `type` present on every content file
  (`index.md`/`log.md`/`CLAUDE.md` exempt — an entry-point doc is governance pointing at the
  bundle, not bundle content, per 4.15); `index.md` carries no frontmatter; all `index.md` links
  resolve; flags unresolved two-`---`-block frontmatter collisions; flags an unquoted colon in a
  frontmatter value (`unquoted-colon-in-value` — this script's own hand-rolled parser tolerates
  it, but a real YAML parser downstream doesn't: an unquoted `": "` or a trailing `:` starts an
  ambiguous nested mapping and fails to load, even though nothing here errors on it — a
  `description` like `Final deliverable: participant profiles` needs the whole value quoted to be
  safe); flags a misspelled `.okfignore` sitting unread at bundle root (`ignore-filename-typo`, e.g.
  `.okignore` — see below, this fails silently otherwise).
- `python3 scripts/sync_check.py <path>` — disk-vs-`index.md` diff: orphans (on disk, unlinked)
  and dangling links (linked, missing on disk).
- `python3 scripts/staleness.py <path> [--threshold-days N] [--as-of YYYY-MM-DD]` — flags content
  files whose frontmatter `timestamp` exceeds the threshold (default 180 days).
- **`.okfignore`** (read by validate/sync-check/staleness, not a standalone script): an optional
  plain-text file at the bundle root, one relative path or directory prefix per line. **Any excluded
  markdown file — Inert or Active-out-of-band — needs to be listed here**, or `validate.py` will
  flag it for missing frontmatter/`type` regardless of whether it's linked from `index.md`; linking
  alone only satisfies `sync_check.py`'s orphan check, it does nothing for `validate.py`'s per-file
  checks or `staleness.py`. (A non-markdown excluded asset, like a `.jsx`/`.csv` source file, never
  needs this — these checks only ever look at `.md` files in the first place.) The two sub-cases
  differ only in whether they *also* get an `index.md` line: **Inert** (4.3) gets none — that's the
  whole point, "safe to genuinely forget" — so `.okfignore` is the only place it's recorded at all.
  **Active, out-of-band** (4.3) gets both: the required one-line note in `index.md` (for a human or
  agent to know why it's there) *and* the `.okfignore` entry (for the checks to leave it alone).
  **The filename is exactly `.okfignore` — not `.okignore`.** Get it wrong and nothing errors:
  `read_excludes` just never finds the file, so every entry in it silently stops applying and the
  files it was meant to exclude get flagged (or worse, don't, if they happen to already carry
  frontmatter) with no signal pointing at the actual cause. `validate.py` checks for this typo
  directly (`ignore-filename-typo`) rather than relying on a human to notice the exclusion "isn't
  working."
- `python3 scripts/log_check.py <path>` — cross-references files git reports as changed
  (`git status --porcelain`, scoped to `<path>`) against `log.md`'s text; flags any changed content
  file whose basename never appears in `log.md`. **This includes `index.md` itself** — only
  `log.md` is exempt from needing its own basename mentioned — so every section in 4.12 that edits
  `index.md` needs a corresponding `log.md` line naming it (e.g. "Updated `index.md`"), not just a
  line for whichever content files that section converted. Skips cleanly (exit 0) if `<path>` isn't
  inside a git repo — this is the check that directly targets the most common way an OKF bundle
  drifts: a file moves and the index follows, but nobody writes down that it happened.
- `python3 scripts/full_check.py <path> [--staleness-threshold-days N]` — runs all of the above,
  one combined JSON report with a `pass`/`failures` summary and matching exit code.

These checks are read-only — none of them move, rename, or write to any file. They report findings;
judgment about what to do with a finding (e.g. "is this orphan a real miss or an intentional
Exclude?") stays a workflow step (Step 4 for UC1, Step 5 for UC2; Step 6, once built, for UC3), not
something a mechanical check decides on its own.

## Step 3 — Safety gates

The skill can do structural damage once a workflow moves, archives, renames, or writes into a
project — these four gates are enforced checks, not printed advice a user can skip past. Steps 4
and 5 (UC1, UC2) already wire the clean-tree check in at 4.11 and the protocol-version stamp at
4.14; UC3 (Step 6, once built) must wire in the relevant gates the same way, not skip them because
it's "just" the lightweight maintenance path.

- **Clean-tree check** — `python3 scripts/clean_tree.py <path>`. Confirms `<path>` is inside a git
  repo and `git status` (scoped to `<path>`) is clean. Exits non-zero on either a non-repo target or
  a dirty tree, with the specific dirty files listed. **Hard stop, no override**: if this fails on an
  already-tracked but dirty tree, tell the user to commit or stash first — don't proceed on their
  say-so alone. Git history is the rollback mechanism this replaces "copy the project first" with.
  If it fails because the target isn't a git repo yet, that's `scripts/init_git.py <path>`'s job
  (4.11) — a companion mutator, not part of this check, that seeds a `.gitignore` for any detected
  vendored dependency directory (`node_modules/`, `__pycache__/`, `.venv/`, and similar — never a
  blind universal list, only names actually found on disk, and only `dist/`/`build/`/`target/` when
  a corroborating manifest is also present; `vendor/` is deliberately never auto-ignored, since Go
  and PHP projects routinely commit it on purpose) before making the baseline commit, so that
  directory never gets staged into the first commit by accident. It also excludes, unconditionally,
  any subdirectory that itself contains a `.git` — a bare `git add -A` folds a nested repo in as a
  submodule-style gitlink (a commit pointer, not the directory's actual files) with no
  `.gitmodules` to explain it, silently, rather than erroring.
- **Live-target migration gate** — a conversational checkpoint, not a single script: before writing
  into a live or shared target (a project's real `docs/` folder, a repo other people already pull
  from), name the specific write (which files, which target directory), and require the user to
  confirm both that a backup exists and what the rollback method is. A generic "yes" does not
  satisfy this. `python3 scripts/live_target_gate.py <target_dir> <backup_path>` checks the one
  mechanical precondition underneath that confirmation — that the claimed backup path actually
  exists, actually contains files, and isn't just the target directory again — so the checkpoint
  isn't resting on an unverified claim. Run it, show the result to the user, and still require
  their explicit go-ahead even when it passes.
- **Scale flag** — `python3 scripts/scale_flag.py <path> [--threshold N]` (default 100 — the working
  range flat, index-first loading stays effective for before an agent has to page through too much
  at once). Informational only, always exits 0 — surface the flag if present as a recommendation
  (smaller batches, extra review), never as a refusal to proceed.
- **Protocol-version stamp** — `python3 scripts/protocol_stamp.py <path>`. Writes a single trailing
  HTML comment into `<path>/index.md` recording which revision of this migration protocol the
  bundle last passed against (`PROTOCOL_VERSION` in the script — a hand-maintained constant, since
  this skill folder is meant to be copied standalone and can't assume any particular protocol
  document exists alongside it wherever it lands). Idempotent: re-running replaces the existing
  stamp line rather than duplicating it. Run this as the last step of any workflow that touches
  `index.md` — Step 4.14 wires it in for UC1, Step 5.5 hands off into that same 4.14 for UC2.
- **CLAUDE.md updater** — `python3 scripts/claude_md_update.py <path> [--index-name NAME]
  [--log-name NAME] [--entry-point NAME]`. Installs or updates, in place, the marker-delimited
  orientation block described in Step 4.15. Idempotent — safe to run on a bundle that already has
  a current block. Step 4.14 wires it in for UC1 (as 4.15), Step 5.5 hands off into that same 4.15
  for UC2, Step 6.3 wires it in for UC3 maintenance.

## Step 4 — UC1 workflow: existing markdown corpus

Runs once Step 1 detects UC1. Work through these in order — each is a real step with its own
failure mode seen at least once on a real run; skipping one to save time is how the gap it exists
to catch gets through instead. Steps marked **Ask** are judgment checkpoints: state what needs a
decision and why, never pick a default silently.

### 4.1 Inventory
Run `python3 scripts/inventory.py <path>`. Report the numbers back to the user before doing
anything else — this is the baseline everything else gets compared against, and it must come from
the script's output, not a hand count (a hand-summed file count has produced a wrong total on a
real run before).

### 4.2 Name the corpus-shape questions — **Ask**
Before designing anything, answer (from evident signals, or by asking the user if unclear):
does this corpus have non-markdown assets? Does anything already carry non-OKF frontmatter? Are
there dated series (reports, newsletters, logs)? Does an informal index/CLAUDE.md-equivalent
already exist that needs merging or replacing? Are there phased plans, or is this steady-state
reference content? Don't assume a prior project's answers transfer.

**If there's no human available to answer an "Ask" checkpoint** (an unattended or CI-driven
invocation — a real gap on a full-scale run where every checkpoint in this step had to be
self-answered): don't block silently or guess without a trace. Answer the
question yourself from the evident signals, but write the answer and its reasoning into `log.md` as
you go, the same way a human's answer would get recorded — so a later reader can tell a judgment
call was made here and see why, rather than finding an unexplained decision baked into the bundle.

### 4.3 Curation pass — **Ask per file/asset-class**
Decide the fate of every file (and every non-markdown asset *class*, not each file in the class)
against this fixed category set:

| Category | Meaning | Applies to |
|---|---|---|
| **Keep** | Enters the bundle as active content, frontmatter added/merged. | Current, accurate, standalone-useful docs. |
| **Archive** | Enters `archive/`, content unchanged, `status: archived`. | Completed plans, superseded designs, anything with real "this happened" value — if in doubt, archive; it's the one operation a `log.md` entry can't undo, unlike delete. |
| **Extract → Archive** | One linked operation: pull the still-true facts out of a completed plan into a new present-tense `ref-*.md` (Keep, active), then move the original into `archive/` unchanged (Archive). | A completed plan whose checkboxes are done but whose content (a config, a flow, a feature list) is still true and would otherwise vanish into `archive/` with nothing active linking to it. |
| **Drop / Delete** | Removed entirely, no trace in the bundle. | Scratch notes, duplicate drafts, abandoned drafts with no completed work, and — usually — a pre-existing informal index/README that `index.md` fully replaces (see note below). |
| **Exclude from bundle** | Stays on disk untouched, outside the bundle's index — not deleted, not archived. Splits into **Inert** (nothing depends on it, safe to forget — list it in `.okfignore`, Step 2, so it isn't flagged as an orphan) and **Active, out-of-band** (still in real use outside the bundle's retrieval path — write one line in `index.md` naming what it is and why it's excluded-but-present, or it reads as forgotten scratch later). | Source/export assets already captured elsewhere, regenerable artifacts, utility/tooling scripts, standing test/comparison fixtures. |

**Both Archive and Extract → Archive still need an `index.md` entry** (under an "Archive" heading
or similar) — moving a file to `archive/` doesn't exempt it from being linked; sync-check (Step 2)
flags an unlinked archived file as an orphan same as anything else.

**The pre-existing informal index/README this bundle replaces** (surfaced by 4.2) is a case worth
naming on its own: it's usually Drop, since its navigational function is fully absorbed by the new
`index.md`. Archive it instead only if it also carries content not otherwise captured anywhere else
in the corpus — check that before dropping it, don't drop by default just because it looks like a
pure index.

Record decisions in a table (file → type guess → decision → why) as you go — this table is the
direct input to the bundle build in 4.12, don't re-derive it later. Treat this pass as a first
cut, not final: 4.5 re-checks it specifically for one pattern this pass tends to miss.

### 4.4 Ground-truth check — branches on whether a live codebase exists
Specs and stable references are reasonably safe to curate on internal consistency alone. Anything
that tracks a live, changing system — design/UI docs, implementation plans with checkboxes,
anything claiming "done" — needs to be checked against the actual system, not just read for
internal consistency. **Checkbox state is a claim, not a fact.** If a live codebase exists, read
the source directly for anything a doc claims is true of it (a route, a component, a copy string)
— don't just re-read the doc more carefully. If no live codebase is available, fall back to a
staleness-by-date proxy instead (`scripts/staleness.py`) and say so explicitly rather than silently
treating the weaker check as equivalent. Flag every claim that doesn't hold up in the curation
table from 4.3; don't fix the target system's code as a side effect of this check (that decision
belongs to whoever owns it) — record the finding.

**A correction recorded only in the file, not in its `index.md` entry, is invisible to an index-first reader.** When this check finds a claim that doesn't hold up and the fix is "flag it in place" rather than "delete/rewrite it" (e.g. a stale sample value, a superseded number, a contradiction with another file), write the flag in *both* places: an in-file note where the claim actually sits, and a matching clause in that file's `index.md` description. An agent working from the index never opens a file the index describes as unremarkable — it only goes looking for a known issue if the index says one exists there. A flag that only lives in-file protects a reader who happens to open that exact file, which an index-first bundle is specifically designed to avoid needing. Re-run this check after any later pass edits `index.md` wholesale (a bundle-wide description rewrite, a directory reshuffle) — regenerating descriptions from a template or from "what the file is about" will silently drop hand-written flags that don't fit the template, the same way a rename pass can silently miss files a first coverage claim said were done.

**The date-fallback has a compounding failure mode at scale, not just a per-file weakness.** On a
real 53-file run, 32 of the 53 source files carried no in-doc date evidence at all, and a
single-commit git history gave no help either — a very ordinary "we just imported these docs" shape,
not an edge case. 4.12's instruction (use the migration date, mark it undated) is still the right
call per-file, but the aggregate effect is that most of the bundle's `timestamp` values end up as
same-day migration-date placeholders — which means `staleness.py` will never flag anything in this
bundle as stale by date again, because none of the dates are real. If more than roughly a third of a
corpus is landing on the undated fallback, say so as its own finding (not just per-file notes) and
tell the user the staleness check's coverage is degraded for this bundle until real dates get
supplied — don't let the aggregate risk stay invisible inside individually-reasonable per-file calls.

### 4.5 Extract → Archive re-scan — a distinct second pass, not folded into 4.3
Look again specifically at every file marked Keep in 4.3 that is a completed, checkbox-heavy plan.
A completed plan can survive the first pass as "Keep" simply because its content still reads as
accurate on its own — the miss becomes visible by comparing it against sibling files *already*
marked Archive/Extract→Archive in the same pass. If two completed plans of the same shape got two
different first-pass verdicts, that's the signal to re-open the one that didn't get flagged.

### 4.6 Rename/terminology pass — only if applicable
Run this only if the project has been renamed or its terminology has materially changed (product
rename, pricing-model change, a deprecated tool still described as live). Order substitution
patterns longest-match-first (full name before its bare form); explicitly exclude path/filename
references (a directory name, a `spec-oldname-v2.md` filename) from the substitution — a blind
bulk replace corrupts those; never touch `archive/` — archived files keep the old name on purpose.

**A rename that's real but materially incomplete is a third case, not a yes/no.** A real run hit a
product mid-rename — code and billing cut over, DNS and verification not — where neither
name was yet "current" in a way ground truth could confirm. Running the substitution would assert a
fact not yet true; refusing to touch it at all would leave the corpus silently split across two
names with no explanation. In this case, don't run the substitution — leave each file in whatever
name its own source used — but do state the in-progress rename explicitly in `index.md` (which name
is which, and that neither is authoritative yet), so a reader isn't left to infer it.

### 4.7 Inbound-link check — before moving or classifying any file
For every file about to be archived, extracted, renamed, or otherwise moved, grep the rest of the
tree (and any other already-shipped OKF bundle the target project has) for its filename — not just what
it links out to, but what links *into* it. A file with zero outbound links can still be load-bearing
if something else points at it. If a check finds a hit **and the referencing file survives this
pass**, move the referenced file in its own isolated step and verify the inbound link resolves at
the new path before touching anything else — don't bulk-move first and fix links after. If the
*referencing* file is itself a Drop candidate in this same pass, the link disappears along with it
— no separate fix-up step needed, but don't decide that silently: note in the 4.3 curation table
that the inbound reference was resolved by the referencer's own removal, not by an edit.

### 4.8 Frontmatter-collision resolution
If a file already carries non-OKF YAML frontmatter, merge the OKF keys into the same block (a file
can only have one `---` block — `scripts/validate.py` flags any leftover second block as an
error). Where a key name collides but means something different (e.g. an existing `status` meaning
campaign-send-state vs. OKF's `status` meaning doc lifecycle), rename the existing key rather than
dropping either meaning. Where there's no collision, just add the OKF keys alongside what's there.

### 4.9 Directory-shape decision — **Ask if unclear**
Flat, type-based directories (`specs/`, `plans/`, `reference/`) fit a corpus that's *type-heavy* —
a handful of coherent types with many files each. Subject-based directories (named after what the
docs are about, not what kind of doc they are) fit a corpus that's *subject-heavy* — docs that have
nothing in common except their subject label. The deciding factor is corpus shape, not project
size. If subject-based, co-locate companion `ref-*.md` docs next to the asset they describe rather
than bucketing them in one flat `reference/`.

**A corpus can be type-heavy on its face while also being incidentally subject-coherent** (every
design doc in a corpus happens to be about the same redesign; every legal draft happens to be about
the same launch) — this doesn't make it subject-heavy per the test above, since the *type* grouping
is still what a reader would reach for first, but name the coincidence explicitly as the reason
type-based won rather than letting it look like subject-heaviness was never considered.

**After a bulk restructure (many files moved/renamed at once), re-run 4.7's inbound-reference sweep
against every file that *survives in place*** — not just the files being moved. 4.7 as written
reads like a per-file, before-you-move-it check; on a bulk restructure it's easy to run it once for
the batch and consider the sweep done. But a survivor like an in-flight active plan doc can hold
plain-text path mentions in its own prose (a status note, a "next step" pointer, a data-quality
finding naming a file by path) that are neither a markdown link `sync_check.py` would catch nor a
file `4.7`'s per-move grep was scoped to at the time. Confirmed live: a restructure moved
`analysis/transcripts/*.md` and `analysis/extracts/*.md` into `analysis/people/<name>/...`, and only
a follow-up user question ("does this file need updating too?") caught five stale path references
left behind in the surviving plan doc — grep every surviving active file for each *old* path/prefix
right after the restructure, don't wait to be asked.

### 4.10 Non-markdown asset rule
Write this rule explicitly even if the answer is "not applicable" — don't leave it implicit. A
non-markdown asset (data file, spreadsheet, database, HTML export, image) never gets OKF
frontmatter directly. It stays untouched in place, described by a companion `ref-*.md` that carries
the frontmatter, a schema/contents summary, and a relative link to the asset. One companion doc
covers a whole asset class or series sharing a schema (one `ref-*.md` for a 12-file CSV series, not
twelve). An asset that's a source/export already fully captured elsewhere gets no companion doc —
it's Excluded (4.3), since a companion doc for an input rather than a deliverable adds indexing
noise without adding retrievable information. Utility/tooling scripts are excluded as tooling, not
content.

### 4.11 Safety gate before any actual file move
Before executing any move/archive/rename decided above, run `python3 scripts/clean_tree.py <path>`
(Step 3). If it fails, the fix depends on *why*:
- `is_git_repo: false` — the target isn't a git repo yet. Run
  `python3 scripts/init_git.py <path>`, which seeds a `.gitignore` for any vendored dependency
  directory it finds (`node_modules/`, `__pycache__/`, and similar — see Step 3) before making the
  baseline commit, so a large, fully-reproducible directory never gets staged into the first commit
  by accident. Then re-run `clean_tree.py` to confirm it now reports clean.
- Already a repo, tree just dirty — stop and tell the user to commit or stash. Don't execute file
  moves on top of uncommitted state, even if every decision above is already made, and don't run
  `init_git.py` here — it's a no-op on an already-initialized repo by design (retrofitting a
  `.gitignore` onto an existing repo's history is a different, higher-stakes operation).

### 4.12 Build the bundle
Build the `index.md`/`log.md` skeleton first and validate it's well-formed and empty
(`python3 scripts/validate.py <path>`) before converting any real content into it — no frontmatter
on `index.md` itself, `* [Title](path) — description` bullets grouped under headings, `log.md` for
history. Write each file's `description` by asking "what question does this file answer?", not by
summarizing its contents — a plausible-sounding summary can still route an agent to the wrong file.
Convert files **section by section**, updating `index.md` and `log.md` as each section completes —
not as one pass at the end — and run `python3 scripts/full_check.py <path>` after every section.
Apply the non-markdown asset rule (4.10) as you go, writing companion docs alongside the assets
they describe.

**Any checkpoint commit (before the eval gate, before the protocol stamp, before `CLAUDE.md`
update, or any other "commit this state" pause) happens *after* `full_check.py` reports clean, never
before.** Confirmed live: a checkpoint commit was made first and `full_check.py` run second, and it
caught a real mismatch — the protocol-stamp/`CLAUDE.md` change had already been committed without a
matching `log.md` line, the exact drift pattern `log_check.py` exists to catch, now baked into git
history instead of caught before it landed. Fixing it after the fact needs a second commit; running
the check first would have needed none. If a check fails right before a planned commit, fix it and
re-run before committing — don't commit-then-fix.

**`timestamp` frontmatter when the source document carries no date at all:** prefer real evidence
over invention — a git log date for the file, a date mentioned in a sibling doc that references it,
the corpus's own most-recent-known date. If no such evidence exists, don't fabricate a specific date
and present it as fact; use the migration date itself and say in the file's `description` that the
original is undated, so a later reader (human or agent) doesn't mistake a guess for a verified fact.

### 4.13 Eval gate — required, not optional polish
Stage 5+ representative, domain-relevant queries against the finished bundle. **Do not self-score**
— self-scoring your own curation is not a valid eval, since an
agent already familiar with the bundle's structure routes correctly regardless of bundle quality,
masking exactly the gap the eval exists to catch. Hand scoring off to a fresh-context
agent/subagent that has not seen this curation session — see `agents/eval-grader.md`. If the
current harness can't load a bundled `.md` file as its own subagent type (only a fixed set of
built-in subagent types may be available), inline `eval-grader.md`'s
instructions directly into a general-purpose fresh-context subagent's prompt instead — the grader
needing to be genuinely fresh-context and non-communicating is the load-bearing requirement, not
which mechanism gets it there. Score two
independent axes per query, not one blended number:

| Axis | Question it answers | 1 | 3 | 5 |
|---|---|---|---|---|
| **Correctness** | Is the answer itself right? | No useful response / hallucinated | Partially correct, some gaps | Complete, accurate, no invented facts |
| **Diagnostic value** | If the answer is imperfect, does it expose *why*, traceably? | Imperfection is silent | Imperfection noted but vague | Imperfection named, localized to a file/section, actionable |

Pass bar: bundle average ≥4.0/5 on correctness (or a clear win on ≥4 of 5 queries) with no
regressions, scored against the same queries run on the raw pre-bundle files for comparison. The
eval is a gap-finding tool, not just pass/fail — expect it to generate new work (a missing
`ref-*.md`, a companion doc nobody wrote), not just confirm what's already done. If a navigation
aid (an entry-point pointer, a CLAUDE.md block) was added, check separately whether it changes
retrieval *behavior* (which tool got called first), not just answer accuracy — those are different
claims. Whenever a fix responds to something this eval found, re-run the eval — don't hand-adjust
the score based on judgment that the fix "obviously" worked.

### 4.14 Protocol-version stamp
Run `python3 scripts/protocol_stamp.py <path>` (Step 3) once the bundle passes its full check and
eval gate.

### 4.15 CLAUDE.md update
Run `python3 scripts/claude_md_update.py <path>` once the bundle passes its full check, eval gate,
and protocol stamp. Installs (or updates in place) a marker-delimited block in the target project's
`CLAUDE.md` (or pass `--entry-point <name>` for an equivalent agent-entry-point doc): the
`index.md`-first orientation line, the `index.md`/`log.md`-together instruction with the trigger
list for when both need updating (a file added, moved, archived, or its status/description
materially changed), and the enforcement line naming the full check and how to re-run it (invoke
this skill in maintenance mode, or wire it into a pre-commit hook). If `CLAUDE.md` doesn't exist yet, it
creates one containing just this block; if it exists with unrelated content already, it appends
the block rather than merging into it. Idempotent — re-running updates the block in place instead
of duplicating it, so don't skip this step out of caution about running it twice. `CLAUDE.md` itself
needs no OKF frontmatter and no `index.md` link — Step 2's checks exempt it by name, the same way
they exempt `index.md`/`log.md`, since it's governance pointing at the bundle, not bundle content.

### 4.16 Curation guide
Write a short, self-contained `guide-curation-protocol.md` at the bundle root once the directory
taxonomy (4.9) and frontmatter schema are settled — this step depends on both, so it can't move
earlier. Purpose: give whoever maintains this bundle next (human or agent, with or without this
skill installed in their project) a standalone reference for the conventions actually in force
here, without needing this skill, this conversation, or the project this bundle came from. Cover,
in plain language grounded in *this* bundle's own choices, not generic OKF theory:
- the frontmatter fields actually in use here and which are required vs. optional
- the directory taxonomy actually chosen (flat-by-type vs. subject-split) and the corpus-shape
  reason behind it, so a later contributor doesn't "fix" it back to the other shape
- the Keep/Archive/Extract distinction (4.3) and the ground-truth-check habit (4.4) — a completed
  plan or design doc can read as accurate and still be wrong about what's actually shipped
- the index.md/log.md-together habit, with a pointer to `CLAUDE.md`'s own trigger list rather than
  duplicating it verbatim
- the rename/terminology-pass method (4.6), only if this bundle actually needed one — don't
  describe a pass that never ran here
- if this skill is (or will be) installed in the target project's own `.claude/skills/`, one line
  pointing at it for automated drift checks (UC3) and larger future curation batches — the guide is
  a quick static reference, the skill is what actually enforces the rules when invoked; name both,
  don't let the guide silently duplicate what the skill already does on request

Apply the same self-containment discipline this skill's own docs follow: no references to the
project or session that built this bundle, no citations back to *how* a decision here was made,
just the decision and the plain-language reason for it. If a similarly-named guide already exists
at the bundle root, update it in place rather than creating a second one — check for one before
writing. Link it from `index.md` under a short "Process" (or equivalent) heading — it's meta
content about the bundle, not a content file itself, but it still needs to be discoverable
index-first like everything else.

## Step 5 — UC2 workflow: codebase, no knowledge base

Runs once Step 1 detects UC2. Structurally different from Step 4: there's nothing to curate,
because nothing substantial is written yet — this is a **recommender**, not a curation pass.
Grounded in a real gap-fill precedent: building `reference/api-reference.md` and
`reference/data-model.md` from scratch by reading route/service files and a database schema,
because no such docs existed anywhere in that project.

### 5.1 Scan
Run `python3 scripts/scan.py <path>` (Step 2). It reports manifest files, route/entry-point
candidates, data/schema-file candidates, existing markdown files, and a README excerpt — signals
only, not a recommendation yet.

### 5.2 Propose a starter file list — hard-coded rules for v1
Map the scan's signals to a starter file list using this fixed rule table, not a fresh judgment
call each time:

| Signal from 5.1 | Proposed starter file | Reason to give the user |
|---|---|---|
| Any `route_candidates` found | `reference/api-reference.md` | No endpoint/route documentation exists; the only source of truth is the route/handler code itself. |
| Any `schema_candidates` found | `reference/data-model.md` | No schema documentation exists; the only source of truth is the schema file/migrations/DB itself. |
| (always, regardless of other signals) | `index.md` + `log.md` skeleton | Every bundle needs these regardless of what content it starts with. |

This table is deliberately narrow — it only covers the two signal classes there's real run evidence
for. Don't invent additional starter-file types (a competitive-analysis stub, a design-decisions
doc, etc.) as if they were equally evidence-backed; if the scan surfaces something this table
doesn't cover, say so explicitly as an open judgment call rather than silently proposing a file
type with no precedent behind it — name the question, don't assume an answer transfers from a
different kind of project.

**A pre-existing `README.md` here is not the same case as UC1's informal index (4.3).** UC1's rule
("usually Drop, it's fully absorbed by `index.md`") is for a docs-corpus's own internal navigation
aid. A codebase's `README.md` is a different thing — real infrastructure that GitHub, `npm`, and
other tooling outside this bundle actually read. Never Drop it. Propose it as **Exclude, Active,
out-of-band**: it stays exactly where it is, gets a one-line note in `index.md` (why it's there,
why it's not part of the bundle), and goes in `.okfignore` (Step 2) alongside that note — both are
required, not either/or.

No fixed `type` taxonomy exists for these generated files — `type` is a free-form, project-scoped
vocabulary with no required values. `Reference` is a reasonable default for both starter files
proposed above; don't treat it as the only correct value, but don't leave `type` blank pending a
"better" taxonomy either — Step 2's `validate.py` requires it present on every content file
regardless.

Present the proposed list with a one-line reason per file — **not the file content itself yet**,
content generation is 5.4, a distinct later step.

### 5.3 Human sign-off — **Ask, mandatory, not skippable**
Show the proposed list and stop. Do not generate anything until the user explicitly approves the
list, removes items from it, or adds their own. This checkpoint exists specifically so a human
signs off on what gets written into their project before any content is generated — a proposed list
a human would still need to fully rewrite is a failure of 5.2, not something to paper over by asking
harder here.

### 5.4 Generate the signed-off files
For each approved file, generate real content by reading the actual source signals scan found — the
route files for `reference/api-reference.md`, the schema file(s) for `reference/data-model.md` —
not by inventing plausible-sounding content. This is genuinely new, authoritative content (nothing
existed before to curate), so it enters the bundle as **Keep**, not through the fixed curation
category set (4.3) — there's no prior fate to decide, only new content to write correctly.

### 5.5 Hand off into the UC1 workflow
Once the signed-off files are generated, continue from **Step 4.12 (build the bundle)** onward —
build the `index.md`/`log.md` skeleton, convert the new files in (validating/full-checking as you
go), run the eval gate (4.13), stamp the protocol version (4.14), update `CLAUDE.md` (4.15), and
write the curation guide (4.16). Steps 4.1–4.11 (curation pass, ground-truth check, re-scan, rename
pass, inbound-link check, frontmatter-collision resolution) don't apply here — they all presuppose
existing content with a fate to decide, which is exactly what UC2 doesn't have.

Two of 4.12's onward steps need a UC2-specific note:
- **4.13's eval gate** still runs, but scale the query count to the bundle's actual size — "5+" is
  a floor for a real corpus, not a fixed requirement for a 2-file starter bundle. At minimum, ask
  one real query per generated file; don't skip the gate just because the bundle is small, and
  don't pad it with filler queries just to hit a round number either.
- **A small, clean codebase can make raw and bundle tie on correctness** (confirmed on a real
  run — both scored 5.0/5.0), because a careful cold read already hits the ceiling when
  there's little to get wrong. A tie here is a valid pass, not a failed eval — don't force a "clear
  win" framing that isn't there. Report the tool-call/read cost each condition needed as a secondary
  signal in this case (one such run: 3 tool calls bundle-first vs. 14 for the raw read) — the
  bundle's real win on a small clean corpus is retrieval cost, not correctness headroom.
- **Generated docs can surface real bugs while being written** (dead code, unwired handlers, a
  comment/code mismatch) the same way UC1's ground-truth check (4.4) does, even though 5.4 never
  invokes 4.4 directly — writing accurate documentation from source inherently exposes source-level
  discrepancies. Don't bury these as a passive footnote in the generated doc; name them back to the
  user as their own flagged item (e.g. "found while documenting: X appears unused, delete or keep on
  purpose?") since this is exactly the kind of decision the human sign-off (5.3) exists to route to
  a person, not just something an index bullet quietly records for whoever reads it later.
- **4.15's CLAUDE.md update** assumes an entry-point doc already exists to add a line to. A
  from-scratch UC2 project may have none at all — if so, create a minimal one (the `index.md`-first
  line, the `index.md`/`log.md`-together instruction) rather than skipping this step for lack of
  something to edit.

## Step 6 — UC3 workflow: ongoing maintenance of an existing bundle

Runs once Step 1 detects UC3. This is not a re-run of Step 4 — a bundle that already exists doesn't
need re-curating from scratch, it needs drift caught before it compounds. The risk here is the most
common way an OKF bundle actually drifts: a file gets added, moved, or archived, and
`index.md`/`log.md` don't get updated in the same pass.

### 6.1 Run the full check
`python3 scripts/full_check.py <path>`. Nothing UC3-specific here — it's the same Step 2 check every
other path uses, run against a bundle instead of mid-migration content. A clean pass is a valid
outcome — say so and stop, don't invent work. Only treat it as confirmed-clean if `full_check.py`
reports zero findings *and* `log_check.py` isn't `skipped` (i.e. it actually checked git status and
found nothing) — a `skipped: true` result just means "not a git repo," not "confirmed clean," and
should be surfaced as a caveat rather than silently treated as a pass.

### 6.2 Walk findings one at a time — **Ask**, don't bulk-resolve
Don't dump the raw JSON and ask "what do you want to do about all this." Take each finding in turn
and name the judgment it needs, mirroring 4.3's per-file discipline:
- **Orphan (unlinked file on disk):** the same fixed category set 4.3 uses for any file's fate
  applies here too, not just the two most common outcomes — is this a real miss (add the
  `index.md` line), an intentional Exclude never given one (Inert — add to `.okfignore` per Step
  2's rule; Active, out-of-band — add both the `.okfignore` entry and the missing `index.md`
  note), or genuinely stale scratch material with no lasting value (Drop — delete it, then log the
  deletion)? Don't assume any of these — an orphan with no evidence of intent is more likely a real
  miss than a forgotten Exclude, but ask rather than guess, and don't force a Drop-shaped file into
  Exclude just because the bullet only named two outcomes.
- **Dangling link:** was the target file actually deleted (remove the `index.md` line, and confirm
  the deletion itself is logged), or moved (fix the link to the new path)? A move can also be a
  rename, or land in a directory with no existing `index.md` heading to slot it under — confirm
  it's the same document via its content (frontmatter, heading),
  not just a plausible filename match, and add a new heading if none of the existing ones fit rather
  than forcing the link under a heading that no longer describes it.
- **Log-check mismatch (changed file not mentioned in `log.md`):** this is the check that directly
  targets the most common way a bundle's log actually falls behind. Name the specific file and its git-reported change kind
  (added/modified/deleted/renamed — `log_check.py`'s own `kind` field), and ask what happened and
  why, rather than inventing a plausible-sounding log line yourself — the whole point of this check
  is that the change wasn't captured anywhere, so the skill has no ground truth to reconstruct it
  from. A vague catch-all line ("misc updates") defeats the check's purpose as much as no line at
  all; push for the same specificity 6.3 asks for.

  **`log_check.py` only diffs against `git status` (uncommitted changes) — a `mismatches: []`
  result means "nothing uncommitted is unlogged," not "every past move was ever properly logged."**
  A real gap found on a full-scale run: a file move that was already committed, where
  the commit touched `log.md` (e.g. removing the old filename from a historical list) without ever
  adding a new dated entry describing the move, produces a clean `log_check` result even though the
  drift is real — the check has no memory of what a past commit *should* have logged, only of what's
  currently uncommitted. If `validate.py`/`sync_check.py` flag a dangling link or orphan that
  `log_check` stayed silent on, don't take the silence as clearing the file — check whether its
  current filename actually appears in `log.md`'s text before concluding the log is fine.
- **Rename+move landing outside any existing `index.md` heading:** if the resolved dangling
  link's destination doesn't fit an existing section, add a new heading rather than forcing it —
  see the Dangling link bullet above.
- **Stale timestamp:** confirm the content is still accurate before just bumping the date (a stale
  timestamp can mean "needs a fresh look," not just "needs updating to today") — if it's still
  accurate, update `timestamp` and say so in `log.md`; if it's not, that's a Step 4.3-style
  disposition decision (Keep as-is with a correction, Archive, Drop), not a one-line date bump.

### 6.3 Update `index.md`/`log.md` together — the instruction this check enforces
Whatever 6.2 resolves, write both files in the same pass, per the `CLAUDE.md` block's own
instruction and its trigger list for when both need updating together. A `log.md` entry naming the
specific file(s) and what changed is what makes the *next* maintenance run's 6.1 check pass — a
vague entry just moves the failure mode one cycle down the line instead of closing it. If the
bundle predates the CLAUDE.md updater (or the enforcement line is missing/stale for some other
reason), run
`python3 scripts/claude_md_update.py <path>` here too — it's idempotent, so there's no harm running
it on a bundle that already has a current block. Same check for `guide-curation-protocol.md` (4.16):
if the bundle predates that step and has no such file, write one now rather than treating a
maintenance pass as too lightweight for it — do this once per bundle, not on every maintenance run,
so check for the file's existence before writing.

### 6.4 Re-run the full check
Confirm `full_check.py` now passes clean before considering the maintenance pass done — the same
verify-don't-assume discipline 4.12 uses section by section, applied here to the whole (small) diff
at once since a maintenance pass is deliberately lightweight.

## Try it first

Before pointing this skill at a real project, run it against `examples/` — seven small fixture
directories. The first three, one per mode, exist so a new user (or a fresh agent) can see the
mode-detection step actually work before trusting it with anything real; the remaining four exercise
the mechanical checks and each full workflow end to end:

- `examples/uc1-corpus/` — a handful of markdown docs (`plan-launch.md`, `decision-log.md`, a
  spec, meeting notes), no `index.md`/`log.md` pair. Should detect as UC1.
- `examples/uc2-codebase/` — a `package.json` + `src/` with a bare `README.md`, no real docs
  corpus. Should detect as UC2.
- `examples/uc3-bundle/` — an `index.md`/`log.md` pair with curated headings and links to two
  frontmattered content files. Should detect as UC3.
- `examples/checks-fixture/` — a fourth fixture, purpose-built for the mechanical checks above
  rather than mode detection: it deliberately plants a dangling link, an orphan file, a missing
  `type` field, a stale timestamp, an unresolved frontmatter collision, and (once added to git) a
  file changed without a matching `log.md` entry. Every check should flag exactly its planted
  problem and nothing else; run it against `examples/uc3-bundle/` (clean) to see the same checks
  report zero findings by contrast.
- `examples/uc1-realistic/` — a fifth fixture, purpose-built for the Step 4 UC1 workflow: 8 files
  covering every pattern that workflow needs to exercise. `plan-signup-redesign.md` and
  `plan-search-revamp.md` are both completed, checkbox-heavy plans whose content is still true
  (Extract → Archive candidates; the second is deliberately shaped to test 4.5's re-scan pattern
  rather than get caught by 4.3 alone). `guide-deploy-checklist.md` claims a pricing-disclaimer
  footnote shipped — false against `src/pages/pricing.jsx` (the simulated live codebase), testing
  4.4's ground-truth check. `spec-api-auth.md` carries pre-existing non-OKF frontmatter with a
  colliding `status` key, testing 4.8. `notes-standup-2026-05-15.md` is a Drop candidate.
  `data/usage-2026-q2.csv` is a non-markdown asset needing a companion `ref-*.md`, testing 4.10.
  `README.md` is the informal pre-existing index this workflow's bundle replaces.
- `examples/uc2-realistic/` — a sixth fixture, purpose-built for the Step 5 UC2 workflow: a small
  Express-style API (`package.json`, `src/index.js`, `src/routes/{users,orders}.js`,
  `src/db/schema.sql`) with only a bare `README.md` (a title and one setup command) and zero real
  docs. Exercises `scan.py`'s
  route-candidate and schema-candidate detection and 5.2's hard-coded starter-file rules — the
  proposed list should come out to `reference/api-reference.md` (from the two route files) and
  `reference/data-model.md` (from `schema.sql`), plus the mandatory `index.md`/`log.md` skeleton.
- `examples/uc3-maintenance/` — a seventh fixture, purpose-built for the Step 6 UC3 workflow: a
  clean bundle (`index.md`, `log.md`, `roadmap.md`, `ref-api.md`, `guide-onboarding.md`) plus one
  planted orphan, `notes-scratch.md` — on disk, unlinked from `index.md`, not in `.okfignore` —
  with no evidence either way of intent, testing 6.2's "real miss vs. intentional Exclude" judgment
  call directly (sync-check flags it; nothing else in the fixture says which answer is right).
  This orphan case needs no git history — `sync_check.py` diffs disk against `index.md` regardless.
  The log-check drift case (6.2's other named judgment call — an already-committed change whose
  `log.md` entry was never added) does need git history to demonstrate, since `log_check.py` diffs
  against `git status`: init a git repo here, commit the clean baseline as-is, then simulate the
  real failure — move
  `guide-onboarding.md` to `reference/onboarding.md`, update the `index.md` link to match, but don't
  touch `log.md`. Re-running `full_check.py` should now report exactly two new `log_check`
  mismatches — `reference/onboarding.md` (kind `renamed`, since git detects the move) and `index.md`
  itself (kind `modified`, since editing its link is a real, unlogged change to `index.md`) — and
  nothing else new: `sync_check.py` stays clean because the link was fixed, isolating both findings
  to the one check actually designed to catch this failure mode. Build any git-history-dependent
  fixture like this one — in a throwaway committed scratch repo, not inside a working tree that
  itself needs to demonstrate a clean state.

These are also this skill's regression fixtures: the three workflows get tested against these same
directories rather than one-off throwaway examples, so a fixture that starts passing shouldn't
silently start failing later. The safety gates above don't need dedicated fixtures of their own —
they operate on arbitrary paths (a git worktree's clean/dirty state, a target/backup directory
pair) and are straightforward enough to verify directly against any git repo on hand.

## Directory

- `examples/` — the fixture directories above.
- `scripts/` — the seven mechanical-check scripts (`inventory.py`, `scan.py`, `validate.py`,
  `sync_check.py`, `staleness.py`, `log_check.py`, `full_check.py`), the four safety-gate scripts
  (`clean_tree.py`, `live_target_gate.py`, `scale_flag.py`, `protocol_stamp.py`), the CLAUDE.md
  updater (`claude_md_update.py`), and `okf_common.py`, the shared frontmatter/link-parsing helper
  module they all import.
- `agents/` — bundled subagent definitions. `eval-grader.md` is the fresh-context grader Step
  4.13's eval gate hands scoring off to, so the skill never self-scores its own curation.
- No skill-internal `index.md`/`log.md` — this skill's own structure is small enough not to need a
  second tracking layer on top of this file.
