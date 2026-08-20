# init-fixture-none

Deliberately plain: no manifest file, no vendor/build directory anywhere.
`init_git.py` run against this should still `git init` + commit (that's the
actual blocking problem `clean_tree.py` reports), but the resulting
`.gitignore` should contain only `.DS_Store` — no invented entries.
