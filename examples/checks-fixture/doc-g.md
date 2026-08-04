---
type: Note
title: Doc G
description: Added to the fixture without a matching log.md entry, on purpose.
timestamp: 2026-07-05T00:00:00Z
---

# Doc G

log-check should flag this: it changed on disk (added) but is never mentioned in
`log.md` — this is the twice-missed failure mode the check exists to catch.
