# WarmWish — Make someone's winter warmer

WarmWish helps friends, families, and teams run a thoughtful Secret Santa exchange. Groups can set a budget, share private wishlists, draw names fairly, coordinate handovers, and follow a gift from planning to receipt. Winter Warmth and private kindness lists give people more ways to share a little care.

**Live app** [WarmWish on AWS Amplify](https://warmwish-web-ap-south.amplify.app)

## Why WarmWish?

Gift exchanges often leave people juggling chat messages, guessing what to buy, or wondering whether a gift arrived. WarmWish keeps the exchange in one place while protecting each person's private match. Participants can share only the delivery details they are comfortable sharing.

## What you can do

- **Sign in and recover access** with Amazon Cognito, including email confirmation and password reset.
- **Create or join a circle** with a budget, optional exchange date, and invite token. Hosts can rotate the invite while the group is open.
- **Plan gifts privately** with wishlists and directed exclusions. The draw creates a one-to-one assignment without self-matches or excluded pairings.
- **Reveal a match** through a private gift box. The app remembers a revealed match when you return.
- **Arrange a handover** by opting to share an organizer handover, meeting location, or courier address with the matched sender. Hosts can also share a contact method with active group members.
- **Track the gift** through planning, purchased, and delivered. Recipients can confirm receipt and senders can refresh the status.
- **Handle changes** with withdrawal and organizer rescue tasks. Hosts can complete an exchange and delete a completed group. Members, including the host, can leave after completion.
- **Share winter wishes** and pledge help in Winter Warmth. Each member can edit, add, or remove private kindness tasks and mark them done.

## How to try it

1. Sign up or sign in on the live app.
2. Create a circle and share its invite with at least two other participants.
3. Have members save their wishlists, exclusions, and optional delivery preferences.
4. The host draws names. Each participant reveals only their own recipient.
5. Arrange the gift handover, update its progress, and confirm receipt.
6. The host completes the exchange. Explore Winter Warmth and the kindness list from the circle.

## Screenshots

| Desktop landing page | Mobile landing page |
|---|---|
| ![WarmWish desktop landing page](screenshots/ui/landing-desktop.png) | ![WarmWish mobile landing page](screenshots/ui/landing-mobile.png) |

![WarmWish signed-in groups page](screenshots/ui/groups-production.png)

## AWS architecture

```mermaid
flowchart LR
  Amplify[AWS Amplify Hosting] --> User[React + Vite browser app]
  User -->|Sign in / ID token| Cognito[Amazon Cognito]
  User -->|HTTPS + JWT| API[Amazon API Gateway HTTP API]
  API --> Lambda[AWS Lambda: Python]
  Lambda --> Groups[(DynamoDB Groups)]
  Lambda --> Members[(DynamoDB Members)]
  Lambda --> Assignments[(DynamoDB Assignments)]
  Lambda --> CW[Amazon CloudWatch logs and alarms]
```

Amplify hosts the frontend. Cognito authenticates users and API Gateway validates their token. Lambda checks group membership and implements the draw, privacy rules, and gift lifecycle. DynamoDB stores group data and private assignments. CloudWatch provides logs and alarms. AWS SAM defines the backend infrastructure in [infrastructure/template.yaml](infrastructure/template.yaml).

## Data model

- **Groups** hold the budget, organizer, invite state, and exchange status.
- **Members** hold membership, private preferences, gift progress, and kindness tasks.
- **Assignments** hold private giver-to-recipient matches.
- **GSI1** supports listing a user's active groups.

## Privacy and security

- Private wishlists, exclusions, and assignments are scoped to the appropriate user.
- Delivery details are shared with the matched sender after reveal when the recipient opts in. Organizer contact is shared with active group members only when saved.
- The organizer cannot list all assignments. Logs must never contain tokens, invite codes, addresses, or private pairings.
- Keep AWS credentials and test-user passwords outside the repository. Vite settings are public client configuration.

## Run locally

Requirements are Node.js 20+, Python 3.12, and AWS SAM CLI for infrastructure builds.

```powershell
cd frontend
npm ci
Copy-Item .env.example .env.local
npm run dev
```

The example enables local mock mode. To connect to a deployed stack, set `VITE_USE_MOCK=false` and use that stack's public API URL, Cognito pool ID, client ID, and region in `.env.local`. Never put AWS access keys in Vite settings.

## Checks

Run backend tests from the repository root.

```powershell
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Run frontend checks from the repository root.

```powershell
cd frontend
npm ci
npm run lint
npm run build
```

Run the offline infrastructure-script tests from the repository root.

```powershell
python -m unittest discover -s scripts/tests -v
```

GitHub Actions runs backend tests, frontend build and lint, and secret/source checks on pull requests and pushes to `main`.

## Deployment

Validate and build the SAM template from the repository root.

```powershell
sam validate --lint --template-file infrastructure/template.yaml
sam build --template-file infrastructure/template.yaml
sam deploy --guided
```

Use an authorized AWS profile and the intended stage and region. The project uses `ap-south-1`. Amplify builds the frontend from `main` using [amplify.jsonc](amplify.jsonc) and [amplify.yml](amplify.yml). Keep production and development API configuration separate.

## Repository guide

- [frontend](frontend/) — React and Vite application
- [backend](backend/) — Python Lambda handlers and tests
- [infrastructure](infrastructure/) — AWS SAM template
- [scripts](scripts/) — seed, smoke-test, and security utilities
- [API overview](docs/api-documentation.md) — routes and request examples
- [Demo script](docs/demo-script.md) — walkthrough notes

## Team and tools

Team Frostbyte built WarmWish across frontend, backend, AWS infrastructure, matching, and QA. The project used OpenAI Codex, Cursor with Grok 4.7, and Antigravity with Gemini 4 Hydrogen during implementation.

## Demo video

<!-- Add the YouTube URL here after uploading the demo. -->
YouTube link to be added.
