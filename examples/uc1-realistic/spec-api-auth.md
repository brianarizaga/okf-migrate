---
owner: platform-team
status: draft
reviewed: 2026-04-10
---

# Auth API Spec

`POST /login` accepts `{email, password}` and returns a JWT in the `token` field, valid for 24
hours. `POST /refresh` accepts `{token}` and returns a new JWT if the old one is within its grace
period (1 hour past expiry).
