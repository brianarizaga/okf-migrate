---
type: Note
title: Doc H
description: Final deliverable: participant profiles, themes, and open questions.
timestamp: 2026-07-06T00:00:00Z
---

# Doc H

validate.py should flag this as `unquoted-colon-in-value` — the `description`
value's bare colon parses fine through this project's own lenient parser but
breaks a real YAML loader downstream.
