# Signup Redesign Plan

Goal: replace the three-step signup wizard with a single-page form.

## Phase 1 — Backend
- [x] Add `POST /signup` endpoint accepting `{email, password, plan}` in one call
- [x] Validate `plan` against the three tiers: `free`, `pro`, `team`

## Phase 2 — Frontend
- [x] Build single-page `SignupForm` component
- [x] Remove the old three-step wizard routes

## Phase 3 — Rollout
- [x] Ship behind `signup_v2` feature flag
- [x] Flip flag to 100% after one week with no error-rate regression

Status: shipped and flag removed. The single-page form is now the only signup path — accepts
`{email, password, plan}` on `POST /signup`, with `plan` restricted to `free`/`pro`/`team`.
