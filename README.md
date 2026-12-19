# WarmWish — Make someone's winter warmer

WarmWish is a winter gifting and Secret Santa app for friends, families, and teams. It combines a private, budgeted gift exchange with wishlists, directed exclusions, Winter Warmth wishes, and kindness challenges.

**Live app:** [warmwish-web-ap-south.amplify.app](https://warmwish-web-ap-south.amplify.app)

**Source:** [vikramkumar988/WarmWish](https://github.com/vikramkumar988/WarmWish)

**Demo video:** pending team recording; see [`docs/demo-script.md`](docs/demo-script.md).

## The problem and solution

Organizing a remote gift exchange usually means collecting preferences and exclusions in chat, manually finding a valid pairing, and trusting that nobody sees another person's assignment. WarmWish provides one authenticated flow for creating/joining a group, collecting private preferences, drawing a valid one-to-one matching, and revealing only each participant's own recipient.

## Features

- Cognito sign-up/sign-in and membership-protected group pages.
- Groups with budgets and one-time, rotatable invite links.
- Private wishlists and directed exclusions.
- Secret Santa matching with a six-check integrity report and private tap-to-reveal.
- Withdrawal, redraw/invalidation, organizer rescue tasks, and exchange completion.
- Winter Warmth wishes with pledges and a kindness challenge without a leaderboard.
- Local mock mode for development; production uses the real API.

## Screenshots

These are captured from the deployed application:

| Landing page (desktop) | Landing page (mobile) |
|---|---|
| ![WarmWish landing page on desktop](screenshots/ui/landing-desktop.png) | ![WarmWish landing page on mobile](screenshots/ui/landing-mobile.png) |

| Signed-in groups page |
|---|
| ![WarmWish groups page in production](screenshots/ui/groups-production.png) |

## Architecture

```mermaid
flowchart LR
  User[Browser: React + Vite] -->|Sign in / ID token| Cognito[Amazon Cognito]
  User -->|HTTPS + JWT| API[API Gateway HTTP API]
  API --> Lambda[AWS Lambda: Python 3.12]
  Lambda --> Groups[(DynamoDB Groups)]
  Lambda --> Members[(DynamoDB Members)]
  Lambda --> Assignments[(DynamoDB Assignments)]
  Amplify[AWS Amplify Hosting] --> User
  Lambda --> CW[Amazon CloudWatch logs and alarms]
```

The browser gets public frontend configuration from Amplify environment variables and sends Cognito ID tokens to the API. Lambda derives identity from the verified token and checks group membership before returning group data. Matching and assignment writes are handled on the backend; there is no endpoint that lists assignments.

## AWS services

| Service | Use |
|---|---|
| AWS Amplify Hosting | Hosts the Vite single-page app and serves client-side routes |
| Amazon Cognito | User Pool authentication and JWT identity |
| Amazon API Gateway HTTP API | Authenticated REST-style routes and throttling |
| AWS Lambda | Python API handlers, authorization, matching, and lifecycle logic |
| Amazon DynamoDB | Groups, members, and confidential assignments |
| Amazon CloudWatch | Lambda logs, error/throttle alarms, and Logs Insights query |

## Data model

- **Groups:** group name, budget, organizer, lifecycle status, invite hash, draw version, and integrity report.
- **Members:** membership and display name, private wishlist/exclusions, Winter Warmth wish/pledge, and kindness progress.
- **Assignments:** one row per giver, readable only through the participant-scoped reveal flow. The organizer has no assignment-list access.
- **GSI1:** maps a user to their active groups for `GET /groups`.

See [`docs/architecture.md`](docs/architecture.md) and [`docs/INTERFACES.md`](docs/INTERFACES.md) for the full model and frozen API contract.

## Local setup

Requirements: Node.js 20+, Python 3.12, and (for AWS builds) AWS SAM CLI.

```powershell
# Frontend local mock mode
cd frontend
npm ci
Copy-Item .env.example .env.local
npm run dev
```

`.env.example` uses placeholders and `VITE_USE_MOCK=true`. To use a real stack, replace the public Vite values with the appropriate stack's API URL and Cognito pool/client IDs, and set `VITE_USE_MOCK=false`. Never put AWS access keys or private credentials in a Vite file.

Backend tests:

```powershell
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Frontend checks:

```powershell
cd frontend
npm ci
npm run lint
npm run build
```

Part 3 offline script tests:

```powershell
python -m unittest discover -s scripts/tests -v
```

## Deployment

The SAM template is [`infrastructure/template.yaml`](infrastructure/template.yaml). Validate and build before deploying:

```powershell
sam validate --lint --template-file infrastructure/template.yaml
sam build --template-file infrastructure/template.yaml
sam deploy --guided
```

Choose `Stage=dev` first and the `ap-south-1` region; use an AWS named profile with credentials kept on the operator's machine. For production, use `Stage=prod` and the production Amplify origin. The production web app is connected to the public GitHub repository's `main` branch and deploys on changes merged there. Its repository-root `amplify.jsonc` defines the frontend build and SPA route fallback. See the Part 3 notes for stack-specific values and safe deployment history.

## API reference

The 21 routes, authorization behavior, examples, and common errors are in [`docs/api-documentation.md`](docs/api-documentation.md). The source-of-truth contract remains [`docs/INTERFACES.md`](docs/INTERFACES.md).

## Security and privacy

- Every application API request uses a Cognito ID token; identity is the verified JWT `sub`.
- Group data requires membership; outsiders receive a not-found response to avoid confirming private group existence.
- Wishlists and exclusions are private to their owner. Members can reveal only their own recipient.
- No route lists assignments, including for the organizer. The draw write is transactional and the first reveal freezes it.
- Logs contain stable request metadata only. Never log request bodies, tokens, invites, wishlists, exclusions, or assignments.
- Frontend configuration is public; AWS credentials remain outside the repository.

## Team contributions

Work was divided across four lanes: Part 1 (React frontend), Part 2 (core API and group handlers), Part 3 (AWS infrastructure, CI, security, release), and Part 4 (matching, draw/reveal/withdraw lifecycle, and QA). The task index and individual notes record ownership and evidence: [`task.md`](task.md) and [`docs/notes/`](docs/notes/).

## AI tools used

The part notes report these tools as used during implementation: OpenAI Codex, Cursor with Grok 4.7, and Antigravity with Gemini 4 Hydrogen. See each part's notes for task attribution.

## Demo

The demo script targets less than three minutes and avoids exposing credentials or assignments: [`docs/demo-script.md`](docs/demo-script.md). **Demo recording link:** pending the team's recording and upload.
