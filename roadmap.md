# WarmWish — Roadmap

Milestones are **ordered gates, not calendar days** (D-54). A task may start as soon as its dependencies are merged; a milestone does not have to be "perfect" first.
Owner of this file: Part 3. Detailed tasks: `task.md` and `docs/parts/`.

## 1. Milestones at a glance

| Gate | Name | Exit criteria (all must be true) |
|---|---|---|
| **M0** | Foundation & contracts | Public repo exists; all docs + folder skeleton on `main`; CI runs; Part 2 helper modules (router, errors, database, authorization, logging, refs) merged; `matching.py` + its tests merged; frontend scaffold runs locally in mock mode |
| **M1** | Auth + create/join + deployed skeleton | Dev stack deployed with SAM; Cognito sign-up/login works from the UI; `POST /groups`, `GET /groups`, `GET /groups/{id}`, `GET …/me`, `POST …/join`, `GET …/members` work against the dev API; Amplify serves a public URL; `VITE_*` values published |
| **M2** | Core Secret Santa end to end | Wishlist, exclusions, settings, invite rotation; `draw`, `integrity`, `reveal` implemented; dashboard + wishlist + exclusions + reveal pages on the real API; one full run: create → join ×5 → draw → reveal |
| **M3** | Reliability & differentiation | Withdraw (all 4 branches), rescue tasks, complete; race tests green; integrity panel; Winter Warmth + kindness; seed script + smoke test; security suite passes on dev |
| **M4** | Ship | Prod stack + Amplify prod verified; E2E and security tests on prod/dev recorded; polish + a11y; README, screenshots, AWS proof, accurate AI-tools list; demo script and recording; repo public; deployed URL works from a fresh browser |

### M4 status (2026-12-19)

Production stack and Amplify deployment are live. P1-17–19, P2-13, and P4-11–12 have evidence in the part notes; production smoke, public route fallback, and signed-in refresh checks passed. Part 3 API documentation, demo script, and fresh-browser public URL verification are complete. M4 is **not yet closed**: P2-14 remains unchecked by its owner; P3-15 awaits the actual demo recording link; P3-16 needs AWS console proof screenshots; X-05 feature freeze and X-07 team demo rehearsal have not been recorded. The live P4 dev E2E rerun failed because the shared autouse test fixture injected Moto's dummy credentials over the valid AWS profile; the fixture fix is in this branch, and a post-fix live rerun is pending.

## 2. Parallel lanes

```mermaid
flowchart LR
    subgraph P3["Part 3: AWS, security, delivery"]
      A3["Repo + docs + CI"] --> B3["SAM template + dev stack"] --> C3["Amplify + seed + smoke"] --> D3["Security suite + alarms"] --> E3["Prod deploy + README + demo"]
    end
    subgraph P2["Part 2: Backend core"]
      A2["Router, errors, db, authz, logging, refs"] --> B2["Groups, join, members, me"] --> C2["Wishlist, exclusions, settings, invite"] --> D2["Wish, kindness, tests"]
    end
    subgraph P4["Part 4: Matching, draw, QA"]
      A4["matching.py + tests"] --> B4["draw, integrity, reveal"] --> C4["withdraw, rescue, complete, race tests"] --> D4["E2E + regression"]
    end
    subgraph P1["Part 1: Frontend"]
      A1["Scaffold, theme, api.js + mock"] --> B1["Landing, auth, create, join, list"] --> C1["Dashboard, wishlist, exclusions, reveal"] --> D1["Draw, integrity, withdraw, warmth, kindness"] --> E1["Polish, real API, screenshots"]
    end
    A3 -. "merged docs" .-> A2
    A3 -. "merged docs" .-> A4
    A3 -. "merged docs" .-> A1
    A2 -. "helpers on main" .-> B4
    B3 -. "dev stack + VITE values" .-> B1
    B3 -. "dev stack" .-> B2
    B2 -. "endpoints live" .-> C1
    B4 -. "draw/reveal live" .-> C1
    D4 -. "results" .-> E3
    E1 -. "screenshots" .-> E3
```

## 3. Dependency table (who waits for whom)

| Task | Needs |
|---|---|
| Anyone's first commit | Part 3: docs + skeleton merged |
| Part 4 handlers (draw, reveal, withdraw, lifecycle) | Part 2 helper modules on `main` (M0); `matching.py` |
| Part 1 real-API switch | Part 3 dev stack + `VITE_*`; Part 2 M1 endpoints |
| Part 1 reveal page on real API | Part 4 reveal + draw live |
| Part 3 smoke test and seed script | Part 2 M1/M2 and Part 4 draw/reveal on dev |
| Part 3 security suite | All endpoints deployed on dev |
| Part 3 README/screenshots | Part 1 screenshots; Parts 2/4 test results |
| Prod deploy | M3 exit criteria met |

## 4. Critical path

Part 3 docs merge → **Part 2 M0 helpers** → Part 3 dev stack → Part 2 M1 endpoints → Part 4 draw/reveal → Part 1 real-API reveal flow → Part 3 security suite → prod deploy → README/demo.
The two likeliest stalls: **Part 2's M0 helpers** (blocks Part 4) and **Part 3's dev stack** (blocks real-API work). Prioritise both; everything else has slack.

## 5. Sync points (short team huddles, not meetings)

| When | Check |
|---|---|
| End of M0 | Everyone can run their part locally; docs read and vetoes raised; ownership table accepted |
| Dev stack live | `VITE_*` values received; one login → `GET /groups` round-trip proven |
| First full draw/reveal | 5 test users complete the flow; list defects by part |
| Feature freeze (before M4 polish) | No new features; only bugs, polish, docs |
| Pre-demo | Fresh-browser run of the deployed URL; seed data loaded; screenshots captured |

Official submission deadline and code-freeze target: confirm on the hackathon portal and write it into `docs/notes/part-3-notes.md`.

## 6. Cut line (D-54, `CONTEXT.md` §5)

Protect, in order: authentication → group create/join → wishlist → matching → private reveal → atomic draw & withdrawal → AWS deployment. Then integrity report → Winter Warmth → polish → docs/demo. If short on time, drop in this order: stretch IAM split (D-18) → CloudWatch dashboards → animations beyond reveal → kindness page → Winter Warmth. Never cut authorization, privacy, atomicity or tests for the draw.

## 7. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Part 2 M0 slips and blocks Part 4 | Part 4 starts with `matching.py` + tests (pure Python); Part 2 pushes helpers first, before any endpoint |
| AWS beginner mistakes (IAM, CORS, JWT audience) | Part 3 owns all AWS config; decisions D-07, D-37, D-38 are prescriptive; checklist in Part 3 brief |
| Frontend/backend shape drift | Frozen `INTERFACES.md`; `mockApi.js` mirrors it; contract-change protocol |
| Race conditions in draw/withdraw | `inputVersion`/`drawVersion` + transactions; dedicated race tests |
| Accidental leak of assignments | No list route; `assignments_store.py` is the only accessor; static route test; security suite |
| Demo fails live | Seed script, prod smoke test, rehearsed script, pre-recorded fallback clips |
| Merge conflicts | Single-owner paths; lazy routing; per-part notes; rebase-before-PR |
