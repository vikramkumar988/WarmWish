"""Permanently remove a completed exchange and its private records."""

from services import assignments_store, database
from services.authorization import require_authenticated_sub
from services.constants import GROUP_STATUS_COMPLETED, MEMBER_STATUS_ACTIVE
from services.context import RequestContext
from services.errors import ApiError
from services.responses import ok

_DELETING = "DELETING"


def delete_group(ctx: RequestContext) -> dict:
    sub, group_id = require_authenticated_sub(ctx), ctx.group_id
    group = database.get_group(group_id, consistent=True)
    if not group:
        raise ApiError(404, "NOT_FOUND", "Group not found")
    if group.get("ownerSub") != sub:
        member = database.get_member(group_id, sub, consistent=True)
        if not member or member.get("memberStatus") != MEMBER_STATUS_ACTIVE or group.get("status") == _DELETING:
            raise ApiError(404, "NOT_FOUND", "Group not found")
        raise ApiError(403, "FORBIDDEN", "Only the organizer can delete this group")
    if group.get("status") == GROUP_STATUS_COMPLETED:
        try:
            database.update_item(
                "groups", {"groupId": group_id}, "SET #s = :deleting",
                condition="#s = :completed AND ownerSub = :owner", names={"#s": "status"},
                values={":deleting": _DELETING, ":completed": GROUP_STATUS_COMPLETED, ":owner": sub},
            )
        except database.ConditionalCheckFailed:
            raise ApiError(409, "INVALID_GROUP_STATE", "Group state changed. Please retry.") from None
    elif group.get("status") != _DELETING:
        raise ApiError(409, "INVALID_GROUP_STATE", "Only completed groups can be deleted")

    # Once marked, normal group access is blocked. Cleanup can safely be retried.
    members = database.list_members(group_id, consistent=True)
    keys = assignments_store.query_all_keys_for_group(group_id)
    actions = [{"op": "delete", "table": "members", "key": {"groupId": group_id, "userSub": m["userSub"]}} for m in members]
    actions += [{"op": "delete", "table": "assignments", "key": key} for key in keys]
    for start in range(0, len(actions), 80):
        database.transact_write(actions[start:start + 80])
    database.transact_write([{
        "op": "delete", "table": "groups", "key": {"groupId": group_id},
        "condition": "#s = :deleting AND ownerSub = :owner", "names": {"#s": "status"},
        "values": {":deleting": _DELETING, ":owner": sub},
    }])
    return ok({"deleted": True})
