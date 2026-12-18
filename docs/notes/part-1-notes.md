# Part 1 notes

## AI tools

- Codex (OpenAI) — frontend M0 implementation and review.

## P1-01 — scaffold

**Status:** implementation prepared on `part-1/frontend-m0`; production build passes locally.

- Added the Vite + React entry point, Tailwind Vite integration and approved runtime dependencies under `frontend/`.
- Installed frontend dependencies are available in this workspace; `npm run build` succeeds.

## P1-02 — theme and shared components

**Status:** implementation prepared; production build succeeds.

- Added responsive WarmWish landing page, cream/burgundy/gold theme tokens, responsive navigation, feature cards and snowfall that respects reduced motion.
- Added reusable Button, Card, Input, Modal, Toast, Spinner, EmptyState, ErrorState, StatusBadge, Stepper, SnowFall and GiftBox components.

## P1-03 — API client and mock mode

**Status:** implemented with mock mode; real API integration awaits Part 3 environment values and deployed backend routes.

- Added typed API errors, contract-aligned route wrappers, Cognito ID-token authorization and sign-out/redirect on any 401.
- Mock mode is the default unless `VITE_USE_MOCK=false`; mock data stays in memory and resets on reload. Reveal is only invoked through the explicit `reveal()` API method.
- Added kindness catalog and shared validation limits from the frozen interface contract.

## P1-04 to P1-16 — app routes and flows

**Status:** UI flows and mock/API wiring implemented; real Cognito and live API validation are blocked on Part 3 values and deployed endpoints.

- Added sign-up, email confirmation, sign-in and sign-out using `aws-amplify/auth`; configures from `VITE_COGNITO_USER_POOL_ID`, `VITE_COGNITO_CLIENT_ID`, and `VITE_AWS_REGION`.
- Added landing, groups, create, join, dashboard, wishlist, exclusions, tap-to-reveal, Winter Warmth, and Kindness pages.
- Dashboard includes status, membership progress, integrity checks, organizer settings, invite rotation, draw, rescue tasks, resolve actions, completion and withdrawal confirmation.

## Verification

- `npm run build` passed: Vite 7.3.8, 2,330 modules, 6.58 seconds.
- `git diff --check` passed.
- `rg "localStorage|sessionStorage|dangerouslySetInnerHTML" frontend/src` returned no matches.
- Real Cognito sign-up, multi-user invite, live backend and deployed URL flows remain unverified because Part 3 has not published Cognito/API values (`docs/notes/part-3-notes.md`).
- `git pull --rebase origin main` attempted before work; GitHub DNS was unavailable in this environment. The local branch began from the clean `main` clone.
