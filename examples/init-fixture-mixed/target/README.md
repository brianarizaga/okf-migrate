# Not a Rust build directory

This directory is deliberately named `target/` without a sibling `Cargo.toml`,
to prove `init_git.py` does not auto-ignore it — Tier 2 names require their
corroborating manifest, not just a name match.
