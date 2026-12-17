# WarmWish — Shared Project Context

**Project:** WarmWish — *Make someone's winter warmer.*
**Event:** AWS Winter Hacks 2026 (Bharat Builds Tour), Dec 17–20, 2026
**Team:** 4 students, AWS beginners · **Region:** `ap-south-1` (Mumbai)
**Repo name:** `warmwish-aws-winter-hacks` (must be public)

This file is the product-level truth. Technical contracts live in `INTERFACES.md`, design in `architecture.md`.

---

## 1. What WarmWish is

A festive gifting and kindness platform that makes winter celebrations more inclusive. It combines:

- Secret Santa gift exchange with budgets
- Private wishlists and gift preferences
- Intelligent, privacy-preserving Secret Santa matching (with exclusion rules)
- Winter Warmth Wishes (small wishes + anonymous pledges)
- A Kindness Challenge

**Target users:** college students, friends in different cities, families, office teams, online communities, people celebrating away from home.

**Emotional goal:** people feel included, appreciated and remembered in winter.

## 2. Hackathon submission requirements

- Working, **publicly accessible deployed** product
- **Public GitHub repo** (`warmwish-aws-winter-hacks`)
- Project write-up (README)
- **Accurate** disclosure of AI coding tools used (list only tools actually used)
- Demo video **< 3 minutes** (target 2:50)
- Must visibly use AWS services (Amplify, Cognito, API Gateway, Lambda, DynamoDB, CloudWatch)

## 3. MVP scope

### Must-have (A–J)

| ID | Feature | Key rules |
|---|---|---|
| A | Authentication | Register, login, logout through Amazon Cognito. Authenticated API calls. |
| B | Create group | Name, min/max budget, random invite code, invite link/code |
| C | Join group | By invite code; no duplicate membership; only members can see group data |
| D | Wishlist | Private; user edits own list |
| E | Exclusions | User lists people they must not be matched with; backend validates |
| F | Intelligent matching | Perfect bipartite matching: one recipient per giver, one giver per recipient, no self, exclusions respected, impossible configs rejected, nothing partially saved |
| G | Private reveal | A participant sees only their own recipient (+ recipient's wishlist). **No API lists all assignments, including for the organizer.** |
| H | Withdrawal | Before first reveal → invalidate and redraw. After first reveal → assignments frozen; organizer-managed rescue gift. |
| I | Winter Warmth Wishes | Optional small wish; anonymous pledge to fulfil. Lightweight. |
| J | Kindness Challenge | A few suggested acts; mark completed |

Plus the **Draw Integrity report** (visible after a draw; never shows who gives to whom).

### Explicit skip-list (do NOT build)

AI chatbot · AI gift recommendations · Bedrock · real payments · shipping · GPS · real-time chat · mobile app · blockchain · delivery tracking · microservices.
Optional AWS services (S3, SNS, EventBridge) only if the core is already working and verified.

## 4. Approved tech stack (do not silently change)

| Layer | Choice |
|---|---|
| Frontend | React + Vite, Tailwind CSS, React Router, Framer Motion, Lucide React |
| Frontend auth lib | `aws-amplify` v6 (`aws-amplify/auth` only) |
| Backend | Python 3.12, AWS Lambda (single function, internal routing at first) |
| API | API Gateway **HTTP API** with Cognito **JWT authorizer** |
| Auth | Amazon Cognito User Pool |
| DB | DynamoDB (3 tables) |
| Hosting | AWS Amplify Hosting |
| Monitoring | CloudWatch |
| IaC | AWS SAM (`infrastructure/template.yaml`) |

## 5. Priorities (if time runs short, preserve 1–7)

1. Working authentication
2. Group creation and joining
3. Wishlist
4. Correct matching algorithm
5. Secure private reveal
6. Atomic draw and withdrawal behaviour
7. AWS deployment
8. Draw integrity report
9. Winter Warmth feature
10. UI polish
11. Documentation and demo

**Do not sacrifice correctness or privacy for animations.**

## 6. Visual direction

Premium Christmas theme — deep burgundy, warm cream, muted gold, Christmas-red accents, rounded cards, subtle shadows, snowfall, gift-box reveal animation, confetti. Avoid a garish red-and-green look. Fully responsive. The **reveal screen** is the demo highlight.

## 7. Demo storyline (2:50)

Problem (0:20) → create group & invite (0:35) → exclusions, draw, integrity report (0:35) → private reveal (0:25) → Winter Warmth + kindness (0:25) → AWS proof: Amplify, Cognito, CloudWatch Lambda logs, DynamoDB (0:20) → closing line (0:10):
*"WarmWish. Because no one should feel forgotten this winter. Let's make someone's winter warmer."*

## 8. Glossary

| Term | Meaning |
|---|---|
| Giver / Recipient | Secret Santa roles in a single assignment |
| Draw | Computing and saving a full perfect matching |
| `drawVersion` | Counter incremented every time a new full matching is saved or invalidated |
| `inputVersion` | Counter incremented whenever matching inputs change while group is `OPEN` (members or exclusions) |
| First reveal | The first successful `GET /reveal` by any participant; moves group `DRAWN → REVEALING`; assignments are frozen from here |
| Rescue task | Organizer-visible item created when a participant withdraws after first reveal and leaves someone without a Santa |
| Invite token | `<groupId>.<CODE>` shared with friends; only a salted hash of `CODE` is stored |
| Part 1–4 | The four parallel work streams (see `docs/parts/`) |

## 9. Team roles → parts

The original roles (Frontend, Backend, AWS/Security, Algorithm/QA) map to the four parts. Two responsibilities were rebalanced to even the load:
README/screenshots/seed data moved to **Part 3**; draw/reveal/withdraw **endpoints** moved to **Part 4** (next to the algorithm they depend on). See `DECISIONS.md` D-10.
