# Part 2 notes

## AI tools

Cursor, using Grok 4.7, wrote the P2-01–P2-05 helper modules and their unit tests in this session.

## Milestone

M0 helper layer on branch `feat/p2-m0-helpers`. Endpoints (P2-06 onward) are not implemented yet. Part 4 handler modules are not imported at startup; `app.py` keeps them as lazy `"module:function"` strings.

## What was built

| Task | Modules |
|---|---|
| P2-01 | `backend/app.py`, `backend/services/errors.py`, `backend/services/responses.py`, `backend/services/context.py` |
| P2-02 | `backend/services/database.py`, `backend/services/refs.py`, `backend/services/constants.py`, `backend/services/validation.py`, `backend/services/invites.py` |
| P2-03 | `backend/services/authorization.py` |
| P2-04 | `backend/services/logging.py` |
| P2-05 | `backend/tests/conftest.py` plus `backend/tests/api/test_*.py` |

Runtime dependencies stay the standard library and `boto3` (Lambda provides boto3). Dev dependencies are in `backend/requirements-dev.txt` (`pytest`, `boto3`, `moto[dynamodb]`).

### Behaviour Part 4 can rely on

- `RequestContext.sub` comes only from `requestContext.authorizer.jwt.claims.sub`. A missing or blank claim raises `ApiError(401, "UNAUTHORIZED", "Unauthorized")`. Body, query, and path are never a fallback. A missing JWT that API Gateway rejects still never reaches Lambda; that 401 body stays `{"message":"Unauthorized"}` (D-66).
- `build_context` parses a payload v2 event. Empty body → `{}`. Invalid JSON or a non-object → `400 VALIDATION_ERROR`. `group_id` reads path parameter `id` only.
- `ok(data, status=200)` and `error_response(error, request_id)` return Lambda proxy responses. The error body is `{"error": {"code", "message", "requestId"}}` plus `details` when present. Unhandled exceptions become `500 INTERNAL_ERROR` with message `Something went wrong` and no traceback.
- Unknown `routeKey` → `404 NOT_FOUND`. `OPTIONS` is answered in the Lambda with CORS headers and no JWT. Allowed origin defaults to `http://localhost:5173` (`CORS_ALLOWED_ORIGINS` for more, comma-separated). A foreign origin gets no `Access-Control-Allow-Origin`. `*` is never reflected. API Gateway remains the production CORS layer (D-37).
- `load_group_access(ctx, *, organizer_only=False, allowed_statuses=None, consistent=False)` order: missing group → 404; missing or non-`ACTIVE` member (including `WITHDRAWN`) → 404 with the same message; organizer required → 403 `FORBIDDEN`; status not allowed → 409 `GROUP_NOT_OPEN` when `allowed_statuses == {"OPEN"}`, otherwise `INVALID_GROUP_STATE`.
- `log_event` is keyword-only and writes one JSON line: `requestId`, `routeKey`, `status`, `durationMs`, and `errorCode` when set. It cannot take a body, wishlist, exclusion, invite code, token, or assignment.
- DynamoDB names come from `GROUPS_TABLE`, `MEMBERS_TABLE`, `ASSIGNMENTS_TABLE`. Reads are `GetItem` or `Query` (paginated). GSI1 access is `query_user_memberships(sub)` (`GSI1PK = USER#<sub>`).
- `transact_write` actions look like `{"op": "put"|"update"|"delete", "table": "groups"|"members"|"assignments", ...}`. A cancelled transaction raises `TransactionCanceled` whose `reasons` are reason codes only. A failed single-item condition raises `ConditionalCheckFailed`.
- Invite helpers: `generate_invite_code` (10 Crockford base32 chars, no I/L/O/U), `build_invite_token`, `hash_invite_code` (`sha256(f"{groupId}:{code}")`), `verify_invite_code` (`hmac.compare_digest`, dummy hash when the stored hash is missing).
- `member_ref(group_id, sub)` is `sha256(f"{group_id}:{sub}:ref").hexdigest()[:16]`.

GSI1 in the moto fixture uses `INCLUDE` and lists `memberStatus` as the non-key attribute. `groupId` and `userSub` are the table keys, so DynamoDB projects them automatically. Putting `groupId` in `NonKeyAttributes` is invalid on a real table.

### Usage example

```python
from services.authorization import load_group_access
from services.database import list_members
from services.responses import ok

def handle_draw(ctx):
    access = load_group_access(
        ctx, organizer_only=True, allowed_statuses={"OPEN"}, consistent=True
    )
    members = list_members(access.group["groupId"], consistent=True)
    return ok({"status": access.group["status"], "memberCount": len(members)})
```

Part 4 tests can import `make_event`, `make_group`, and `make_member` from `tests.conftest`. The moto fixture is `aws_tables`. It creates `WarmWishGroups-dev`, `WarmWishMembers-dev` (with GSI1), and `WarmWishAssignments-dev` from the env vars above.

## How to test

From the repo root, in a Python 3.12 shell:

```text
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest tests/api -q
.\.venv\Scripts\python -m pytest tests/api -v --tb=short
```

The quiet command is the one in the Part 2 brief (`cd backend && pytest tests/api -q`). No AWS account is used; moto mocks DynamoDB.

## Evidence

Command (2026-12-18):

```text
cd backend
.\.venv\Scripts\python -m pytest tests/api -q --tb=short
```

```text
.....................................                                    [100%]
37 passed in 4.20s
```

### Full M0 suite after compatibility fixes

PR #5 includes fixes found when the newer helper/API tests were added. GitHub Actions on commit `4e81bcb` passed the complete backend test job. The local `.venv` on the project owner's machine references a missing Python 3.12 installation, so the GitHub Actions result is the current verification. [See PR #5](https://github.com/vikramkumar988/WarmWish/pull/5).

Command:

```text
.\.venv\Scripts\python -m pytest tests/api -v --tb=short
```

```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\anura\WarmWish\backend\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\anura\WarmWish\backend
configfile: pytest.ini
collecting ... collected 37 items

tests/api/test_authorization.py::test_active_member_and_organizer PASSED [  2%]
tests/api/test_authorization.py::test_identity_ignores_forged_sub_in_body_query_and_path PASSED [  5%]
tests/api/test_authorization.py::test_missing_group_missing_member_and_withdrawn_are_404 PASSED [  8%]
tests/api/test_authorization.py::test_status_codes_follow_authorization_order PASSED [ 10%]
tests/api/test_authorization.py::test_any_status_when_filter_omitted PASSED [ 13%]
tests/api/test_database.py::test_source_has_no_scan_call PASSED          [ 16%]
tests/api/test_database.py::test_table_names_come_from_env PASSED        [ 18%]
tests/api/test_database.py::test_now_iso_and_new_id PASSED               [ 21%]
tests/api/test_database.py::test_put_get_update_round_trip_converts_numbers PASSED [ 24%]
tests/api/test_database.py::test_list_members_queries_every_status_and_gsi_finds_the_user PASSED [ 27%]
tests/api/test_database.py::test_query_follows_pagination PASSED         [ 29%]
tests/api/test_database.py::test_transaction_put_and_cancelled_condition PASSED [ 32%]
tests/api/test_database.py::test_deserialize_number_map_and_null PASSED  [ 35%]
tests/api/test_logging_and_app.py::test_log_event_accepts_only_the_safe_fields PASSED [ 37%]
tests/api/test_logging_and_app.py::test_log_event_error_code_is_one_json_line PASSED [ 40%]
tests/api/test_logging_and_app.py::test_route_table_matches_contract_and_is_not_imported_at_load PASSED [ 43%]
tests/api/test_logging_and_app.py::test_unknown_route_is_404_envelope PASSED [ 45%]
tests/api/test_logging_and_app.py::test_lazy_dispatch_and_handler_exception_hides_secrets PASSED [ 48%]
tests/api/test_logging_and_app.py::test_handler_api_error_uses_envelope PASSED [ 51%]
tests/api/test_logging_and_app.py::test_options_preflight_skips_jwt_and_rejects_foreign_origin PASSED [ 54%]
tests/api/test_logging_and_app.py::test_missing_jwt_on_a_real_route_is_401 PASSED [ 56%]
tests/api/test_logging_and_app.py::test_ok_helper_still_used_by_doubles PASSED [ 59%]
tests/api/test_responses_context.py::test_ok_envelope PASSED             [ 62%]
tests/api/test_responses_context.py::test_error_envelope_includes_details_without_a_trace PASSED [ 64%]
tests/api/test_responses_context.py::test_api_error_signature PASSED     [ 67%]
tests/api/test_responses_context.py::test_context_reads_sub_route_and_group_id PASSED [ 70%]
tests/api/test_responses_context.py::test_missing_jwt_sub_is_401_even_if_body_has_sub PASSED [ 72%]
tests/api/test_responses_context.py::test_empty_body_is_object_and_invalid_json_is_validation_error PASSED [ 75%]
tests/api/test_responses_context.py::test_base64_json_body_decodes PASSED [ 78%]
tests/api/test_responses_context.py::test_group_id_requires_path_id PASSED [ 81%]
tests/api/test_validation_refs_invites.py::test_limits_and_kindness_catalog PASSED [ 83%]
tests/api/test_validation_refs_invites.py::test_clean_text_normalises_and_strips_controls PASSED [ 86%]
tests/api/test_validation_refs_invites.py::test_clean_text_does_not_echo_the_rejected_value PASSED [ 89%]
tests/api/test_validation_refs_invites.py::test_require_int_rejects_bools_and_bounds PASSED [ 91%]
tests/api/test_validation_refs_invites.py::test_require_list_and_unknown_keys_hide_values PASSED [ 94%]
tests/api/test_validation_refs_invites.py::test_member_ref_is_stable_16_hex_chars PASSED [ 97%]
tests/api/test_validation_refs_invites.py::test_invite_generate_hash_and_verify PASSED [100%]

============================= 37 passed in 4.21s ==============================
```

Fail count: 0. Pass count: 37.

## What others need

- Part 4 can import `load_group_access`, `list_members`, `client`, `table_names`, and `make_event` with no changes to those signatures.
- Do not add a route that lists assignments. Do not log anything except through `log_event`.
- Table names must be set in the Lambda environment before any database call. This code does not create AWS resources.
- Handler modules for the route table do not exist yet, so invoking a real route returns `500 INTERNAL_ERROR` until P2-06+ and Part 4 add them.
