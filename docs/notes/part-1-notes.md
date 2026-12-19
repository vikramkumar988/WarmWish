# Part 1 notes

## AI tools

- Codex (OpenAI) — frontend M0 implementation and review.

## P1-19 — production real-API verification (2026-12-19)

**Status:** complete. This production verification supersedes earlier notes that said live Cognito/API checks were pending.

- Verified the deployed Amplify app with `VITE_USE_MOCK=false`, production API Gateway URL, and production Cognito configuration.
- Signed in with a seeded demo account in a fresh browser profile. `/groups` loaded two groups without a visible API error; hard refresh preserved the Cognito session and reloaded the group list.
- Opened a seeded group dashboard and hard-refreshed it; the signed-in dashboard loaded again without a visible API error.
- Production route checks returned HTTP 200 for `/`, `/auth`, `/join?token=...`, `/groups`, and a nested `/groups/.../reveal` route after the Amplify SPA fallback fix. Screenshots: `screenshots/ui/landing-desktop.png`, `screenshots/ui/landing-mobile.png`, and `screenshots/ui/groups-production.png`.
- Frontend lint and production build are recorded in Part 3's M4 verification. No credentials, tokens, or assignment data were saved in screenshots or notes.

## P1-01 — scaffold

**Status:** implementation merged to `main`; production build passes locally.

- Added the Vite + React entry point, Tailwind Vite integration and approved runtime dependencies under `frontend/`.
- Installed frontend dependencies are available in this workspace; `npm run build` succeeds.

## P1-02 — theme and shared components

**Status:** implementation prepared; production build succeeds.

- Added responsive WarmWish landing page, cream/burgundy/gold theme tokens, responsive navigation, feature cards and snowfall that respects reduced motion.
- Added reusable Button, Card, Input, Modal, Toast, Spinner, EmptyState, ErrorState, StatusBadge, Stepper, SnowFall and GiftBox components.

## P1-03 — API client and mock mode

**Status:** implemented; local mock behavior and production real-API integration are verified. See P1-19 below for current production evidence.

- Added typed API errors, contract-aligned route wrappers, Cognito ID-token authorization and sign-out/redirect on any 401.
- Mock mode is the default unless `VITE_USE_MOCK=false`; mock data stays in memory and resets on reload. Reveal is only invoked through the explicit `reveal()` API method.
- Mock draw now finds a valid matching under directed exclusions, reports `NO_VALID_MATCHING` when none exists, and exposes an organizer-only development control to arm a one-shot `DRAW_CONFLICT` before retrying the draw.
- Mock withdrawal follows the documented states: redraw or invalidate before the first reveal; after reveal, keep assignments frozen, create a rescue task containing only the orphaned recipient's name, and return `recipientWithdrawn` to the affected giver. Withdrawn members lose access and cannot rejoin.
- Added kindness catalog and shared validation limits from the frozen interface contract.

## P1-04 to P1-16 — app routes and flows

**Status:** UI flows and mock/API wiring implemented. Production Cognito sign-in, group loading, and refresh persistence are now verified; see P1-19 below. This does not claim every page has had a separate live end-to-end browser run.

- Added sign-up, email confirmation, sign-in and sign-out using `aws-amplify/auth`; configures from `VITE_COGNITO_USER_POOL_ID`, `VITE_COGNITO_CLIENT_ID`, and `VITE_AWS_REGION`.
- Added landing, groups, create, join, dashboard, wishlist, exclusions, tap-to-reveal, Winter Warmth, and Kindness pages.
- Dashboard includes status, membership progress, integrity checks, organizer settings, invite rotation, draw, rescue tasks, resolve actions, completion and withdrawal confirmation.

## P1-04 to P1-08 — M1 frontend implementation

**Status:** implementation complete. Production Cognito/API behavior for sign-in, groups, and refresh persistence is verified in P1-19.

- Code review confirmed the auth service and return-to guard, public landing page, create-group invite-token flow, join page token handling, and authenticated groups list are implemented.
- On 2026-12-18, `npm run lint` and `npm run build` passed from `frontend/` on the current `main` content.
- This closes the frontend implementation tasks only. It does not record checkpoint X-02; that still needs the deployed dev stack and a successful login followed by `GET /groups`.

## P1-09 to P1-12 — M2 frontend implementation

**Status:** frontend screens are implemented. Production group listing and dashboard refresh are verified in P1-19; not every M2 flow was separately exercised in the browser during this release check.

- The dashboard shows the group status stepper, budget, member wishlist and exclusion progress, and organizer settings / invite controls. Settings edit the name and budget; settings and invite rotation are disabled after the group leaves `OPEN`. Rescue-task requests are limited to organizers during `REVEALING`.
- The wishlist enforces the 20-item and 80-character limits from `LIMITS`, keeps the privacy note, and becomes read-only after completion.
- Exclusions use the caller's `memberRef` values, omit self, cap selection at 10, explain directed semantics, and become read-only once the group is no longer `OPEN`.
- Reveal starts the gift opening animation and calls `GET /reveal` only from the gift-box tap, animates the recipient card, launches confetti for a normal recipient, and displays the `recipientWithdrawn` notice without dereferencing a missing recipient.
- On 2026-12-19, `npm run lint` and `npm run build` passed after these M2 UI changes.
- The UI cannot yet be called end-to-end complete: Part 2's wishlist/exclusion handlers and Part 4's draw, integrity, and reveal handlers must be merged and deployed before real-API verification or checkpoint X-03.

## P1-13 to P1-16 — M3 frontend implementation

**Status:** frontend implementation is complete. Current lint/build checks pass, and production sign-in/group/dashboard flows are verified in P1-19; the browser check was not a full M3 lifecycle exercise.

- The draw flow maps `NO_VALID_MATCHING`, `NOT_ENOUGH_PARTICIPANTS`, and `DRAW_CONFLICT` to actionable messages; a conflict refreshes group, members, and integrity, and offers a retry while the group remains open. The integrity panel shows the six contract checks, draw version, and participant count without exposing assignments.
- Withdrawal is unavailable to the organizer and after completion. Other members see status-specific confirmation copy, then leave to `/groups` with the outcome message. Organizer rescue tasks include loading/error/empty states, offline-action guidance, idempotent resolve controls, and exchange completion.
- Winter Warmth supports setting, clearing, and pledge-locked wishes; pledge/unpledge controls show the caller's own pledge state, explain anonymity, handle pledge races, and show empty/loading/error states. Wish text follows the 140-character limit.
- Kindness displays the eight fixed challenges and the signed-in member's own completion count only, with per-action pending and error feedback; there is no leaderboard.
- The development-only draw-conflict control is now hidden from production builds.
- The UI consumes the frozen `api.js` function contracts. The matching Part 2 / Part 4 handlers are merged; the current frontend build/lint acceptance checks pass. See the Part 4 notes for lifecycle test coverage.

## Verification

- `npm run build` passed: Vite 7.3.8, 2,330 modules, 6.58 seconds.
- `npm run lint` and `npm run build` passed after completing the M0 mock scenarios.
- A four-identity mock smoke flow passed: forced `DRAW_CONFLICT`, retry and draw, reveal, post-reveal withdrawal, `recipientWithdrawn`, organizer-only rescue task, resolve, complete, and withdrawn-member access/rejoin checks.
- `git diff --check` passed.
- `rg "localStorage|sessionStorage|dangerouslySetInnerHTML" frontend/src` returned no matches.
- The fresh-browser production validation is recorded in P1-19 above; it covers Cognito sign-in, groups, a group dashboard, and hard refresh, not a new-user sign-up or complete invite-to-reveal browser run.
- `git pull --rebase origin main` attempted before work; GitHub DNS was unavailable in this environment. The local branch began from the clean `main` clone.
