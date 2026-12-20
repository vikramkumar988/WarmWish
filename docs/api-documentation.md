# WarmWish API

The API uses API Gateway HTTP API payload v2, AWS Lambda, and a Cognito User Pool JWT authorizer. The canonical contract, including exact request and response fields, is [`docs/INTERFACES.md`](INTERFACES.md); this page is an overview for developers.

## Base URL and authentication

Use the API URL for the selected stack (`dev` or `prod`) and append the route below. Send a Cognito **ID token** on every application request:

```http
Authorization: Bearer <Cognito ID token>
Content-Type: application/json
```

Successful responses use `{ "data": ... }`; errors normally use `{ "error": { "code", "message", "requestId" } }`. An authorizer rejection is HTTP 401 with `{"message":"Unauthorized"}`. Do not treat the 401 body as the application error envelope.

## Routes

All routes require a valid ID token. Group routes additionally require active group membership; organizer-only routes are marked **Organizer**. Resource state and field rules are defined in `INTERFACES.md`.

| Method and path | Access | Purpose |
|---|---|---|
| `POST /groups` | Authenticated | Create a group and become its organizer/member |
| `GET /groups` | Authenticated | List the caller's active groups |
| `GET /groups/{id}` | Member | Read group details |
| `POST /groups/{id}/join` | Authenticated + invite | Join an open group |
| `GET /groups/{id}/members` | Member | List active members, without private data |
| `GET /groups/{id}/me` | Member | Read the caller's own private group data |
| `PUT /groups/{id}/settings` | Organizer | Change name or budget while open |
| `POST /groups/{id}/invite` | Organizer | Rotate the one-time invite token |
| `PUT /groups/{id}/wishlist` | Member | Replace the caller's wishlist |
| `PUT /groups/{id}/gift-progress` | Member | Record private gift progress or receipt during reveal |
| `PUT /groups/{id}/exclusions` | Member | Replace directed exclusions using `memberRef` values |
| `PUT /groups/{id}/wish` | Member | Set a winter wish or pledge/unpledge |
| `GET /groups/{id}/wishes` | Member | Read other active members' wishes |
| `GET /groups/{id}/kindness` | Member | Read the caller's completed challenge IDs |
| `POST /groups/{id}/kindness` | Member | Complete a fixed kindness challenge |
| `POST /groups/{id}/draw` | Organizer | Draw a valid assignment permutation |
| `GET /groups/{id}/integrity` | Member | Read draw checks; never reveals pairings |
| `GET /groups/{id}/reveal` | Member | Reveal only the caller's recipient; first reveal freezes the draw |
| `POST /groups/{id}/withdraw` | Member | Withdraw according to the group's lifecycle state |
| `GET /groups/{id}/rescue-tasks` | Organizer | List rescue tasks without assignment access |
| `POST /groups/{id}/rescue-tasks/{taskId}/resolve` | Organizer | Resolve a rescue task (idempotent) |
| `POST /groups/{id}/complete` | Organizer | Complete a revealed exchange |

## Examples

Create a group (HTTP 201):

```bash
curl -X POST "$VITE_API_URL/groups" \
  -H "Authorization: Bearer $ID_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"groupName":"Winter friends","budgetMin":500,"budgetMax":1500,"displayName":"Asha"}'
```

List the signed-in user's groups:

```bash
curl "$VITE_API_URL/groups" -H "Authorization: Bearer $ID_TOKEN"
```

Join with the group ID from an invite link and its invite code:

```bash
curl -X POST "$VITE_API_URL/groups/GROUP_ID/join" \
  -H "Authorization: Bearer $ID_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"inviteCode":"INVITE_CODE","displayName":"Ravi"}'
```

## Gift handover preferences

The proposed `PUT /groups/{id}/delivery-preferences` route lets an active member save
`{"preferences":{"method":"HOST","instructions":"Meet at reception"}}` or clear it
with `{"preferences":null}`. Methods are `HOST`, `MEET` and `COURIER`. Instructions are
optional and limited to 240 characters. The member's own `/me` response includes saved
preferences. Only their matched giver's explicit `/reveal` response includes them.
Withdrawn recipients' preferences are never returned.

The organizer may separately send `{"organizerContact":"host@example.com"}` to the
same route, or `{"organizerContact":null}` to remove it. The contact is shared with
active group members in `/members` only when the organizer chooses to share it.
No contact information is collected automatically. These additive API changes require
the repository's contract-change review before merging and a SAM deployment after merging.

## Errors and privacy

Common errors include `VALIDATION_ERROR` (400), `NOT_FOUND` (404; also used to hide unauthorized group membership), `FORBIDDEN` (403), `GROUP_NOT_OPEN` / `INVALID_GROUP_STATE` / `DRAW_CONFLICT` (409), `NOT_ENOUGH_PARTICIPANTS` (422), and `NO_VALID_MATCHING` (422). See the full error table in `INTERFACES.md`.

Identity is derived from the verified JWT `sub`, never a request-supplied user ID. The API intentionally has **no route that lists assignments**; organizers cannot read pairings. A participant can reveal only their own recipient. Do not log request bodies, wishlists, exclusions, tokens, invite codes, or assignments.
