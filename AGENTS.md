# AGENTS.md — WarmWish (read this first, every session)

You are one of **four AI coding agents** building **WarmWish** in parallel for AWS Winter Hacks 2026.
Tagline: *"Make someone's winter warmer."* A secure, AWS-powered Secret Santa + winter-kindness platform.

All four agents share the **same context** through the files in this repo. Never rely on memory of
a previous session. Re-read the files below at the start of every session.

## 1. Which part are you?

The human will tell you: **Part 1, 2, 3 or 4**. If they have not, ask before touching any file.

| Part | Role | Owns (summary) | Brief |
|---|---|---|---|
| 1 | Frontend | `frontend/**` | `docs/parts/part-1-frontend.md` |
| 2 | Backend core API | `backend/**` except Part 4 files | `docs/parts/part-2-backend-api.md` |
| 3 | AWS, security, delivery | `infrastructure/**`, CI, README, security tests | `docs/parts/part-3-aws-security-delivery.md` |
| 4 | Matching, draw, reveal, QA | `matching.py`, draw / reveal / withdraw / lifecycle, E2E tests | `docs/parts/part-4-algorithm-draw-qa.md` |

## 2. Read order (mandatory, every session)

1. `docs/CONTEXT.md` — product, scope, priorities
2. `docs/DECISIONS.md` — decisions already made (do not re-litigate)
3. `docs/architecture.md` — system design, data model, state machines
4. `docs/INTERFACES.md` — **frozen API / module contracts** (source of truth)
5. `docs/AGENT_RULES.md` — ownership, git workflow, conflict rules
6. **Your part file** in `docs/parts/`
7. `roadmap.md` and `task.md` — what milestone we are in
8. Skim `docs/notes/part-*-notes.md` — what the other parts have published

## 3. Non-negotiables

1. **Only edit files your part owns** (see ownership table in `docs/AGENT_RULES.md`). Need a change elsewhere? Open a GitHub Issue labelled `needs-pN`, do not edit.
2. **`docs/INTERFACES.md` is a contract.** Do not rename fields, routes, error codes or function signatures. Contract changes follow the protocol in `docs/AGENT_RULES.md`.
3. **Privacy is the product.** No endpoint may ever list all assignments. The organizer has no special access to assignments.
4. **Identity comes from the verified JWT** (`sub` claim), never from request bodies, query strings or path parameters.
5. **JWT alone is not authorization.** Every group endpoint verifies group membership and, where required, organizer role.
6. **React never talks to DynamoDB.** No AWS secret keys in the frontend or in Git.
7. **Never log** request bodies, wishlists, exclusions, invite codes, tokens or assignments.
8. **Never claim a feature is done until it is verified** (test output, curl output, or screenshot). Paste evidence into your notes file.
9. **Stay in MVP scope.** The skip-list in `docs/CONTEXT.md` is binding (no chatbot, no payments, no Bedrock, no chat, ...).
10. **Do not deploy or change AWS resources unless you are Part 3** (or Part 3 explicitly asked you to).
11. Work in **small steps**, one feature at a time. Commit often, with the prefix `[P<n>]`.

## 4. Session checklist

Start: `git pull --rebase origin main` → re-read the files above → check your section of `task.md` → pick the next unchecked task.
End: tick your checkboxes in your part file → update `docs/notes/part-<n>-notes.md` (what is done, how to test, what others need to know) → push your branch.

> Note on tooling: if your Antigravity build reads a differently-named rules file (for example `GEMINI.md` or `.agent/rules/`),
> copy this file there. The kickoff prompts in `docs/agent-kickoff-prompts.md` also tell each agent to read these files explicitly,
> so they work either way.
