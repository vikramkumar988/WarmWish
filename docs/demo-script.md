# WarmWish demo script (target: 2 minutes 45 seconds)

Use the live production URL and pre-seeded demo accounts. Keep passwords and invite tokens out of the recording; sign in before recording if that avoids showing email or verification details. Use the organizer account for the group dashboard and a participant account for reveal. Do not show another participant's recipient.

## Run of show

| Time | Screen / action | Narration |
|---|---|---|
| 0:00–0:15 | Open the public landing page | “WarmWish brings Secret Santa, private wishlists, and small acts of kindness together for winter.” |
| 0:15–0:35 | Sign in; show My Groups | “Groups are private to signed-in members. The app uses Cognito, and the API checks membership on each group request.” |
| 0:35–0:55 | Open the seeded group dashboard; show status, member progress, budget | “The organizer can see group progress and the draw integrity checks, but never the assignment list.” |
| 0:55–1:15 | Show wishlist/exclusions or Winter Warmth | “Each person controls their wishlist and directed exclusions. Winter wishes can be pledged anonymously.” |
| 1:15–1:40 | Show draw status and integrity panel | “The backend checks a full one-to-one matching and commits the draw atomically. The integrity panel reports checks without exposing pairings.” |
| 1:40–2:05 | Switch to a participant account and tap Reveal | “A participant sees only their own recipient. Reveal is an explicit action, and the first reveal freezes the draw.” |
| 2:05–2:25 | Show Kindness challenge and a completed state | “The group can also track small kindness challenges without a public leaderboard.” |
| 2:25–2:45 | Show AWS architecture slide/README links | “WarmWish is hosted on Amplify, authenticated with Cognito, and backed by API Gateway, Lambda, DynamoDB, and CloudWatch.” |

## Recording checklist

- Use a fresh browser profile or clear demo-only session state; verify the public URL loads.
- Check microphone, screen size, and browser zoom before capture. Hide password managers, inboxes, account menus, and unrelated tabs.
- Keep the recording under three minutes. Show only non-sensitive sample group data; never show credentials, tokens, private assignments, or AWS access keys.
- If a live service fails, stop and restart from the prepared demo account. Do not edit or fabricate result screens.
- After recording, upload the video to the team's chosen public/unlisted host, confirm it plays without signing in, then add its link to the README and task notes.

**Recording URL:** pending the team's recording and upload.
