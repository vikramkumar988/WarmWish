# WarmWish — Agent & Team Rules

Applies to all four parts and their AI agents. Goal: four people working in parallel with **no merge conflicts and no contract drift**.

## 1. Golden rules

1. Edit **only files you own** (§2). Everything else: open an Issue `needs-p<N>`.
2. `docs/INTERFACES.md` is frozen. Changes only through §5.
3. Small branches, small PRs, rebase before opening a PR.
4. "Done" = evidence in your notes file (D-59).
5. Never commit secrets. Never run AWS commands that create/delete resources unless you are Part 3.

## 2. File ownership (single owner per path)

| Path | Owner |
|---|---|
| `frontend/**` (incl. `package.json`, `package-lock.json`) | **Part 1** |
| `backend/app.py`, `backend/requirements*.txt`, `backend/pytest.ini` | **Part 2** |
| `backend/handlers/{groups,members,me,wishlist,exclusions,wish,kindness}.py` | **Part 2** |
| `backend/services/{errors,responses,context,validation,constants,refs,authorization,database,logging}.py` | **Part 2** |
| `backend/tests/conftest.py`, `backend/tests/api/**` | **Part 2** |
| Any other new file under `backend/**` not listed for Part 4 | **Part 2** |
| `backend/handlers/{draw,reveal,withdraw,lifecycle}.py` | **Part 4** |
| `backend/services/{matching,draw_service,assignments_store}.py` | **Part 4** |
| `backend/tests/matching/**`, `backend/tests/draw/**`, `backend/tests/e2e/**` | **Part 4** |
| `infrastructure/**`, `.github/**`, `scripts/**`, `amplify.yml`, `.gitignore` | **Part 3** |
| `README.md`, `screenshots/**`, `docs/api-documentation.md`, `task.md`, `roadmap.md`, `AGENTS.md`, security tests | **Part 3** |
| `docs/notes/part-<n>-notes.md` | Part `<n>` only |
| `docs/CONTEXT.md`, `DECISIONS.md`, `architecture.md`, `INTERFACES.md`, `AGENT_RULES.md`, `parts/**`, `WORK_SPLIT.md` | **Frozen** (Part 3 merges approved changes) |

Why this prevents conflicts: no path has two owners, and `app.py` reaches Part 4 code only through lazy strings (D-17), so no import or edit overlap.

If you create a new file, put it in a folder you own. If you must add a new backend service file as Part 4, it goes in `services/` and is named in your notes file.

## 3. Git workflow (D-55)

- **Branch per task:** `part-<n>/<short-name>`, e.g. `part-2/join-group`.
- **Commit prefix:** `[P2] join group transaction`.
- **Before opening a PR:** `git fetch origin && git rebase origin/main`, then run your tests.
- **PR size:** one task or less. Title `[P<n>] <task id> <summary>`. Body: what changed, how you tested, evidence.
- **Review:** another part reviews any PR touching a contract-adjacent file (`app.py`, `database.py`, `authorization.py`, `matching.py`, `api.js`, `template.yaml`). Pairs: P1↔P2, P3↔P4.
- **Merging:** during M0–M1 only **Part 3** merges, after CI is green. From M2 anyone may merge their own approved PR.
- **Never** force-push `main`. Never commit directly to `main`.

### Working in parallel on one machine (Antigravity agents)

If several agents run on the same computer, give each its **own git worktree** so they cannot overwrite each other's files:

```bash
git worktree add ../warmwish-p1 -b part-1/scaffold
git worktree add ../warmwish-p2 -b part-2/backend-core
git worktree add ../warmwish-p3 -b part-3/repo-and-ci
git worktree add ../warmwish-p4 -b part-4/matching
```
Open each folder as a separate Antigravity workspace. If each teammate has their own computer, a normal clone is enough.

## 4. Merge order that avoids trouble

1. **Part 3**: docs + skeleton + CI → `main` (M0 gate). Everyone rebases on it.
2. **Part 2 M0 helpers** (`errors`, `responses`, `context`, `database`, `authorization`, `logging`, `refs`, router) → `main` as early as possible; Part 4 handlers depend on them.
3. Then any order. Rebase onto the latest `main` immediately before each PR.
4. Lockfiles: only Part 1 runs `npm install`. Only Part 2 edits `requirements*.txt`.

## 5. Contract changes (D-61)

1. Open an Issue labelled `contract-change`: what, why, which parts are affected.
2. Each affected part comments "ack".
3. Part 3 edits `INTERFACES.md` (and `DECISIONS.md` if a decision changes) in a PR titled `[P3] contract: …`.
4. All affected parts rebase and update their code in the following hours, not silently earlier.
Additive, backward-compatible fields also need the Issue. If you find a contradiction between docs, raise a `contract-change` Issue; do not guess.

## 6. Hand-off protocol

Publish what others need in **your own notes file**: how to run/test, URLs, ids, sample requests. Hand-offs:

| From → To | What | Where |
|---|---|---|
| P3 → all | Merged docs + skeleton | `main` |
| P2 → P4 | M0 helper modules working | `main`, noted in `part-2-notes.md` |
| P3 → P1, P2, P4 | Dev stack: `VITE_API_URL`, Cognito pool/client ids, table names, test users | `part-3-notes.md` |
| P1 → P3 | UI screenshots (mobile + desktop) | `screenshots/ui/` via PR to P3 or notes link |
| P2, P4 → P3 | Test results and known issues | notes files |

## 7. AWS and secrets safety

- Region is always `ap-south-1`. Use a named CLI profile (`--profile warmwish`).
- **Only Part 3 deploys** (`sam deploy`) or changes AWS resources. Others read.
- Never paste access keys, tokens, invite tokens or passwords into code, issues, chat logs or notes.
- `.env`, `.env.*`, `samconfig.toml` with secrets, `.aws-sam/` are git-ignored. `VITE_*` values are public by nature and contain no secrets.
- Do not run destructive commands (`delete-*`, `rm -rf`, `sam delete`, table deletes) without the human's explicit confirmation.
- Seed script requires `--stack dev|prod` (D-57).

## 8. Code conventions

- **Python 3.12**, type hints, standard library + `boto3` only at runtime (D-39). `snake_case` internally, `camelCase` in JSON/DynamoDB (D-19).
- **No `Scan`**, no table names hard-coded (D-09, D-38).
- **Logging only through `log_event()`** (D-35). Never `print` request data.
- All writes that must not overwrite use `ConditionExpression` (D-47).
- **Frontend:** React function components, Tailwind tokens from D-44, Lucide icons, all HTTP via `services/api.js` (D-41), no `dangerouslySetInnerHTML`, no `localStorage` for group data.
- Error messages never include private data (D-49).

## 9. Definition of Done (every task)

- [ ] Implements the contract exactly (routes, fields, error codes).
- [ ] Tests written and passing; output pasted into your notes file with the task id.
- [ ] No secrets, no sensitive logging, no unrelated file edits.
- [ ] Checkbox ticked in your part file; notes file updated; PR reviewed.

## 10. Session start / end checklist

**Start:** `git pull --rebase origin main` → re-read `AGENTS.md` reading list → check roadmap milestone → read other parts' notes → pick next unchecked task.
**End:** tick boxes → update notes (done / how to test / what others need) → push branch → open PR if the task is complete.

## 11. Blockers

Open a GitHub Issue: label `blocked-by-p<N>`, say exactly what you need (file, function, value). Meanwhile continue with a task that does not depend on it (use mocks / stubs in files you own).

## 12. Time pressure

Protect priorities 1–7 in `CONTEXT.md`. Cut polish first, then docs, then features 9–11. Never cut authorization, privacy or atomicity.
