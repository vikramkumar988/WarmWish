# Part 1 notes

## AI tools

- Codex (OpenAI) — frontend M0 implementation and review.

## P1-01 — scaffold

**Status:** implementation merged to `main`; production build passes locally.

- Added the Vite + React entry point, Tailwind Vite integration and approved runtime dependencies under `frontend/`.
- Installed frontend dependencies are available in this workspace; `npm run build` succeeds.

## P1-02 — theme and shared components

**Status:** implementation prepared; production build succeeds.

- Added responsive WarmWish landing page, cream/burgundy/gold theme tokens, responsive navigation, feature cards and snowfall that respects reduced motion.
- Added reusable Button, Card, Input, Modal, Toast, Spinner, EmptyState, ErrorState, StatusBadge, Stepper, SnowFall and GiftBox components.

## P1-03 — API client and mock mode

**Status:** implemented and verified in local mock mode; real API integration awaits Part 3 environment values and deployed backend routes.

- Added typed API errors, contract-aligned route wrappers, Cognito ID-token authorization and sign-out/redirect on any 401.
- Mock mode is the default unless `VITE_USE_MOCK=false`; mock data stays in memory and resets on reload. Reveal is only invoked through the explicit `reveal()` API method.
- Mock draw now finds a valid matching under directed exclusions, reports `NO_VALID_MATCHING` when none exists, and exposes an organizer-only development control to arm a one-shot `DRAW_CONFLICT` before retrying the draw.
- Mock withdrawal follows the documented states: redraw or invalidate before the first reveal; after reveal, keep assignments frozen, create a rescue task containing only the orphaned recipient's name, and return `recipientWithdrawn` to the affected giver. Withdrawn members lose access and cannot rejoin.
- Added kindness catalog and shared validation limits from the frozen interface contract.

## P1-04 to P1-16 — app routes and flows

**Status:** UI flows and mock/API wiring implemented; real Cognito and live API validation are blocked on Part 3 values and deployed endpoints.

- Added sign-up, email confirmation, sign-in and sign-out using `aws-amplify/auth`; configures from `VITE_COGNITO_USER_POOL_ID`, `VITE_COGNITO_CLIENT_ID`, and `VITE_AWS_REGION`.
- Added landing, groups, create, join, dashboard, wishlist, exclusions, tap-to-reveal, Winter Warmth, and Kindness pages.
- Dashboard includes status, membership progress, integrity checks, organizer settings, invite rotation, draw, rescue tasks, resolve actions, completion and withdrawal confirmation.

## P1-04 to P1-08 — M1 frontend implementation

**Status:** implementation complete and ready for the dev-stack handoff. Live Cognito/API behavior remains unverified until Part 3 publishes the dev values and stack.

- Code review confirmed the auth service and return-to guard, public landing page, create-group invite-token flow, join page token handling, and authenticated groups list are implemented.
- On 2026-12-18, `npm run lint` and `npm run build` passed from `frontend/` on the current `main` content.
- This closes the frontend implementation tasks only. It does not record checkpoint X-02; that still needs the deployed dev stack and a successful login followed by `GET /groups`.

## Verification

- `npm run build` passed: Vite 7.3.8, 2,330 modules, 6.58 seconds.
- `npm run lint` and `npm run build` passed after completing the M0 mock scenarios.
- A four-identity mock smoke flow passed: forced `DRAW_CONFLICT`, retry and draw, reveal, post-reveal withdrawal, `recipientWithdrawn`, organizer-only rescue task, resolve, complete, and withdrawn-member access/rejoin checks.
- `git diff --check` passed.
- `rg "localStorage|sessionStorage|dangerouslySetInnerHTML" frontend/src` returned no matches.
- Real Cognito sign-up, multi-user invite, live backend and deployed URL flows remain unverified because Part 3 has not published Cognito/API values (`docs/notes/part-3-notes.md`).
- `git pull --rebase origin main` attempted before work; GitHub DNS was unavailable in this environment. The local branch began from the clean `main` clone.
