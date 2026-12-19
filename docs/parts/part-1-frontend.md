# Part 1 — Frontend (React UI/UX)

**Mission:** build every required page, polished, safe with tokens, with an unforgettable reveal screen — usable from day one through mock mode, then switched to the real API.

## 0. Read first
`AGENTS.md` → `docs/CONTEXT.md` → `DECISIONS.md` → `architecture.md` → `INTERFACES.md` (**every JSON shape you need is there**) → `AGENT_RULES.md` → this file.
Decisions that govern you: D-07, D-19, D-41–D-44, D-52, D-53, D-62, D-63, D-66.

## 1. Ownership
- **You own:** everything under `frontend/` including `package.json` and `package-lock.json` (you are the only person who runs `npm install`).
- **You may read:** all docs, `docs/notes/part-3-notes.md` (for `VITE_*` values).
- **You must not touch:** `backend/**`, `infrastructure/**`, `.github/**`, `README.md`, `screenshots/**` (hand screenshots to Part 3 in `docs/notes/part-1-notes.md` or `screenshots/ui/` via a PR Part 3 approves).
- Need a backend change or a new field? Issue `needs-p2` / `needs-p4`, or `contract-change` if it alters `INTERFACES.md`.

## 2. Stack and setup
React + Vite, Tailwind CSS (official Vite plugin), React Router, Framer Motion, Lucide React, `aws-amplify` v6 (import only from `aws-amplify/auth`), `canvas-confetti` for confetti. No other runtime dependencies without telling the team.

```bash
# from repo root
npm create vite@latest frontend -- --template react
cd frontend && npm install
npm install react-router-dom framer-motion lucide-react aws-amplify canvas-confetti
npm install tailwindcss @tailwindcss/vite
npm run dev      # http://localhost:5173
```
Env (`frontend/.env.local`, git-ignored; values from Part 3): `VITE_API_URL`, `VITE_COGNITO_USER_POOL_ID`, `VITE_COGNITO_CLIENT_ID`, `VITE_AWS_REGION=ap-south-1`, `VITE_USE_MOCK=true|false`. No secrets here, ever.

Folder layout (all yours): `src/components/`, `src/pages/`, `src/services/{api.js,auth.js,mockApi.js}`, `src/hooks/`, `src/constants/{kindness.js,limits.js}`, `src/App.jsx`, `src/main.jsx`.

## 3. Non-negotiable behaviours
1. **All HTTP goes through `services/api.js`** (D-41): attaches `Authorization: Bearer <ID token>` (from `fetchAuthSession()` → `tokens.idToken`), unwraps `{data}`, converts `{error:{code,message,requestId}}` into a typed `ApiError`. Components never call `fetch`.
2. **Any HTTP 401 ⇒ sign out and go to `/auth`** (D-66). The authorizer's 401 body is not our envelope.
3. **Never send a user id.** Identity is the token. Members are referenced only by `memberRef` (D-62).
4. **Reveal is tap-to-reveal** (D-53): never call `GET /reveal` on page load, prefetch, route preload or `useEffect`. Show a closed gift box; only the tap calls the API.
5. No `localStorage` / `sessionStorage` for group data (D-41). No `dangerouslySetInnerHTML`. Render user text as plain text.
6. Mirror validation limits from `INTERFACES.md` §1 in `constants/limits.js`, but treat the backend as authoritative; display its `message`.
7. Respect `prefers-reduced-motion` (D-43). Animations never delay data.
8. Organizer UI shows **no assignments anywhere** — none exist in the API.
9. Money is shown as **₹** whole numbers.

## 4. Mock mode
`VITE_USE_MOCK=true` makes `api.js` delegate to `mockApi.js`, which implements the same function names and the exact shapes in `INTERFACES.md`, with small artificial latency and an in-memory store (reset on reload). It must be able to simulate: each group status, organizer vs member, errors (`NOT_FOUND`, `GROUP_NOT_OPEN`, `NO_VALID_MATCHING`, `DRAW_CONFLICT`), `recipientWithdrawn`, rescue tasks. A hidden dev panel to switch scenarios is a nice-to-have. When the real API is live, set `VITE_USE_MOCK=false`; do not delete the mock (useful for screenshots/demo fallback).

## 5. API client surface (suggested function names)
`createGroup, listGroups, getGroup, joinGroup, listMembers, getMe, updateSettings, rotateInvite, putWishlist, putExclusions, putWish, pledgeWish(memberRef, pledge), getWishes, getKindness, completeChallenge, draw, getIntegrity, reveal, withdraw, listRescueTasks, resolveRescueTask, completeGroup`.
`joinGroup(token, displayName)` splits the token at its single `.` → path `{id}` and body `inviteCode`.

## 6. Pages and routes (D-42)
All behind the auth guard except `/` and `/auth`. Invite links: `<origin>/join?token=<groupId>.<CODE>`; an unauthenticated visitor is sent to `/auth` and returned to the join URL afterwards.

| Route | Page | Must include |
|---|---|---|
| `/` | Landing | Hero + tagline, how it works (3 steps), features, CTA, snowfall |
| `/auth` | Register / verify / login | Email + name + password; confirmation-code step; sign-out; friendly errors |
| `/groups` | My groups | List from `GET /groups`, status badges, create/join buttons, empty state |
| `/groups/new` | Create group | Name, ₹ min/max, your display name. After creation show the **invite token once** with copy-token and copy-link buttons and a clear "you will not see this again; you can rotate it" note |
| `/join` | Join group | Reads `?token=`; also accepts pasted token; display-name field; maps `INVALID_INVITE`, `GROUP_NOT_OPEN`, `ALREADY_MEMBER`, `GROUP_FULL` to clear messages |
| `/groups/:id` | Dashboard | Status stepper (OPEN → DRAWN → REVEALING → COMPLETED), budget, member list with progress chips (`hasWishlist`, `hasExclusions`), links to wishlist/exclusions/warmth/kindness; **organizer panel**: edit settings, rotate invite, Draw button (enabled when OPEN and ≥ 3 members), complete group, rescue tasks; **Draw Integrity panel**; Reveal CTA when DRAWN+; Withdraw button |
| `/groups/:id/wishlist` | Wishlist | Add/remove up to 20 items, ≤ 80 chars, save, privacy note |
| `/groups/:id/exclusions` | Exclusions | Pick up to 10 members by `memberRef` (never self), directed semantics explained, optional "also exclude in reverse" helper (D-52: just a second ordinary exclusion, but remember you cannot set the *other* person's exclusions — explain it as a suggestion to them instead of silently doing it); read-only after draw |
| `/groups/:id/reveal` | Reveal | Gift box → tap → `GET /reveal` → unwrap animation + confetti → recipient name, wishlist, wish text, budget. If `recipientWithdrawn`, show a kind notice instead. Idempotent: can be reopened later |
| `/groups/:id/warmth` | Winter Warmth | My wish (set/clear; locked when `PLEDGED`), others' wishes with Pledge/Unpledge, "pledged by you" state, anonymity note |
| `/groups/:id/kindness` | Kindness | 8 fixed cards from `constants/kindness.js` (mirror `INTERFACES.md` §9), tap to complete, own progress only, no leaderboard |

### Dashboard integrity panel
Calls `GET /integrity`. Shows the six checks with ✓/✗ and the `drawVersion`, `participantCount`. `null` ⇒ "No draw yet". Never display or guess pairings.

### Withdraw flow
Confirm modal whose text depends on status: `OPEN` (you will be removed), `DRAWN` (the draw may be regenerated), `REVEALING` (assignments are frozen; the organizer will arrange a rescue gift). Organizer sees the button disabled with an explanation (D-06). After success, redirect to `/groups`. Map `outcome` to a short message.

### Rescue panel (organizer)
List `tasks` with recipient display name and status; Resolve button (idempotent). Copy explains the organizer arranges the gift offline.

## 7. Visual design (D-44)
Tailwind tokens in the theme: burgundy `#5B1A2B`, cream `#FBF4E6`, muted gold `#C9A24B`, Christmas red `#B3262E`. Cards `rounded-2xl` + soft shadows, generous spacing, serif display font for headings + clean sans for UI (system or one Google font; add a fallback stack), Lucide icons only. No saturated red/green blocks.
Components to build once and reuse: `Button`, `Card`, `Input`, `Modal`, `Toast`, `Spinner`, `ErrorState`, `EmptyState`, `StatusBadge`, `Stepper`, `SnowFall` (canvas, pointer-events none, off when reduced-motion), `GiftBox` (Framer Motion), `ConfettiBurst`, `ProtectedRoute`.
Accessible: labels on inputs, focus states, button text for icon-only controls, colour contrast ≥ 4.5:1 on cream/burgundy.

## 8. Tasks (tick here; put evidence in `docs/notes/part-1-notes.md`)

**M0**
- [x] **P1-01** Scaffold + dependencies + folder structure + `npm run build` passes
- [x] **P1-02** Theme tokens, layout shell (responsive nav), shared components
- [x] **P1-03** `api.js` (typed errors, token, 401 handling), `mockApi.js`, `constants/kindness.js`, `constants/limits.js`

**M1**
- [x] **P1-04** `auth.js` (signUp, confirmSignUp, signIn, signOut, current user, ID token) + `/auth` page + `ProtectedRoute` with return-to
- [x] **P1-05** Landing page + snowfall
- [x] **P1-06** Create group page (invite token once)
- [x] **P1-07** Join page (`?token=`)
- [x] **P1-08** My groups list

**M2**
- [x] **P1-09** Group dashboard (members, status stepper, organizer settings/rotate invite)
- [x] **P1-10** Wishlist page
- [x] **P1-11** Exclusions page
- [x] **P1-12** Reveal page (tap-to-reveal, gift animation, confetti, `recipientWithdrawn`)

**M3**
- [x] **P1-13** Draw button + Draw Integrity panel (+ error mapping for `NO_VALID_MATCHING`, `NOT_ENOUGH_PARTICIPANTS`, `DRAW_CONFLICT` with retry)
- [x] **P1-14** Withdraw flow, rescue-task panel, complete group
- [x] **P1-15** Winter Warmth page
- [x] **P1-16** Kindness page

**M4**
- [ ] **P1-17** Reduced motion, loading/empty/error states everywhere
- [ ] **P1-18** Mobile (≈ 375px) + desktop pass; capture screenshots (landing, create, dashboard, integrity panel, reveal, warmth) for Part 3
- [ ] **P1-19** Real-API integration finished (`VITE_USE_MOCK=false`), production build verified on the Amplify URL

## 9. Acceptance criteria
- `npm run build` and lint pass; no console errors on the main flows.
- With mock mode **and** with the real dev API, a user can: register → verify → login → create → copy invite → (second user) join → wishlist → exclusions → (organizer) draw → integrity panel → reveal.
- Reveal page makes **zero** API calls until the box is tapped (verify in the Network tab; paste a screenshot or note).
- Refreshing any page never loses auth; expired token ⇒ redirected to `/auth`.
- Layout works at 375px, 768px, 1280px.
- grep proves none of `localStorage`, `sessionStorage`, `dangerouslySetInnerHTML` is used for group data.

## 10. Hand-offs
- **In:** `VITE_*` + test users from Part 3 (M1); frozen shapes from `INTERFACES.md`.
- **Out:** screenshots (M4) → Part 3; "UI works with endpoint X" notes → Parts 2/4; defects you find → Issues `needs-p2` / `needs-p4` with the request, response and `requestId`.

## 11. Pitfalls
- Using the access token instead of the **ID token** (D-07) → every call 401.
- Prefetching the reveal route → freezes the draw unintentionally.
- Showing `sub`/email anywhere (the API does not return them; do not fabricate them).
- Treating 404 on a group route as "bug": for non-members/withdrawn it is correct — show "group not found or you're no longer a member".
- Forgetting the SPA fallback: deep links like `/join?token=…` must work after refresh on Amplify (Part 3 adds the rewrite; test it).
