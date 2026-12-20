import { KINDNESS_CHALLENGES } from '../constants/kindness.js';
const delay = (value, ms = 130) => new Promise(resolve => setTimeout(() => resolve(structuredClone(value)), ms));
const state = { groups: [], members: new Map(), wishes: new Map(), kindness: new Map(), rescue: new Map(), integrity: new Map(), assignments: new Map(), drawConflicts: new Set(), withdrawnMembers: new Map() };
let currentUser = null;
const key = (groupId, user = currentUser.memberRef) => `${groupId}:${user}`;
const get = (groupId) => state.groups.find(group => group.groupId === groupId);
const memberList = groupId => state.members.get(groupId) ?? [];
const ownMember = groupId => currentUser && memberList(groupId).find(member => member.memberRef === currentUser.memberRef);
const isOrganizer = groupId => ownMember(groupId)?.isOrganizer ?? false;
const requireGroup = groupId => {
  const group = get(groupId);
  if (!group || !ownMember(groupId)) throw new ApiError(404, 'NOT_FOUND', 'This group could not be found.');
  return group;
};
const newId = () => crypto.randomUUID().replaceAll('-', '').slice(0, 16);
const now = () => new Date().toISOString();
function findMatching(members) {
  const recipients = new Map();
  const givers = [...members].sort((a, b) => {
    const allowed = member => members.filter(candidate => candidate.memberRef !== member.memberRef && !member.exclusions?.includes(candidate.memberRef)).length;
    return allowed(a) - allowed(b);
  });
  function assign(giver, visited) {
    for (const recipient of members) {
      if (giver.memberRef === recipient.memberRef || giver.exclusions?.includes(recipient.memberRef) || visited.has(recipient.memberRef)) continue;
      visited.add(recipient.memberRef);
      const previousGiver = recipients.get(recipient.memberRef);
      if (!previousGiver || assign(previousGiver, visited)) {
        recipients.set(recipient.memberRef, giver);
        return true;
      }
    }
    return false;
  }
  for (const giver of givers) if (!assign(giver, new Set())) return null;
  return Object.fromEntries([...recipients].map(([recipientRef, giver]) => [giver.memberRef, recipientRef]));
}
function integrityReport(group, members) {
  return { drawVersion: group.drawVersion, generatedAt: now(), participantCount: members.length, checks: { noSelfAssignments: true, exclusionsRespected: true, everyGiverHasOneRecipient: true, everyRecipientAppearsOnce: true, noPartialAssignments: true, savedAtomically: true } };
}

export class ApiError extends Error {
  constructor(status, code, message, details) { super(message); this.name = 'ApiError'; this.status = status; this.code = code; this.details = details; }
}

export async function createGroup({ groupName, budgetMin, budgetMax, displayName, exchangeDate }) {
  const groupId = newId();
  const inviteToken = `${groupId}.MOCKGIFT42`;
  const me = { memberRef: currentUser.memberRef, displayName, isOrganizer: true, wishlist: [], exclusions: [], winterWish: null };
  const group = { groupId, groupName, budgetMin, budgetMax, ...(exchangeDate ? { exchangeDate } : {}), status: 'OPEN', drawVersion: 0, revealStartedAt: null, createdAt: now(), isOrganizer: true, memberCount: 1, openRescueTasks: 0 };
  state.groups.push(group); state.members.set(groupId, [me]);
  state.wishes.set(groupId, []); state.kindness.set(key(groupId), []); state.rescue.set(groupId, []);
  return delay({ group: { ...group }, inviteToken });
}

export async function listGroups() {
  const groups = state.groups
    .filter(group => ownMember(group.groupId))
    .map(({ groupId, groupName, status }) => ({ groupId, groupName, status, isOrganizer: isOrganizer(groupId) }));
  return delay({ groups });
}
export async function getGroup(groupId) {
  const group = requireGroup(groupId);
  const organizer = isOrganizer(groupId);
  const openRescueTasks = organizer ? (state.rescue.get(groupId) ?? []).filter(task => task.status === 'OPEN').length : undefined;
  return delay({ ...group, isOrganizer: organizer, ...(organizer ? { openRescueTasks } : {}) });
}
export async function joinGroup(token, displayName) {
  const [groupId, inviteCode, ...rest] = token.split('.');
  const group = get(groupId);
  if (!group || rest.length || inviteCode !== 'MOCKGIFT42') throw new ApiError(404, 'INVALID_INVITE', 'That invite link is invalid or has expired.');
  if (group.status !== 'OPEN') throw new ApiError(409, 'GROUP_NOT_OPEN', 'This group is no longer accepting members.');
  if (state.withdrawnMembers.get(groupId)?.has(currentUser.memberRef)) throw new ApiError(409, 'INVALID_GROUP_STATE', 'You cannot rejoin a group after leaving it.');
  if (ownMember(groupId)) throw new ApiError(409, 'ALREADY_MEMBER', 'You already joined this group.');
  if (memberList(groupId).length >= 40) throw new ApiError(409, 'GROUP_FULL', 'This group is full.');
  const me = { memberRef: currentUser.memberRef, displayName, isOrganizer: false, wishlist: [], exclusions: [], winterWish: null };
  state.members.set(groupId, [...memberList(groupId), me]); group.memberCount = memberList(groupId).length;
  return delay({ group: { ...group, isOrganizer: false } });
}
export async function setMockIdentity({ displayName, memberRef }) { currentUser = { displayName, memberRef }; return delay({ ...currentUser }); }
export async function getMockIdentity() { return delay(currentUser && { ...currentUser }); }
export async function clearMockIdentity() { currentUser = null; return delay(null); }
export async function simulateScenario(groupId, scenario) {
  requireGroup(groupId);
  if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can simulate draw scenarios.');
  if (scenario !== 'DRAW_CONFLICT') throw new ApiError(400, 'VALIDATION_ERROR', 'Unknown mock scenario.');
  if (get(groupId).status !== 'OPEN' || memberList(groupId).length < 3) throw new ApiError(409, 'INVALID_GROUP_STATE', 'A draw conflict can only be simulated before an eligible draw.');
  state.drawConflicts.add(groupId);
  return delay({ scenario, armed: true });
}
export async function listMembers(groupId) {
  requireGroup(groupId);
  const members = memberList(groupId).map(member => ({
    memberRef: member.memberRef,
    displayName: member.displayName,
    isOrganizer: member.isOrganizer,
    isMe: member.memberRef === currentUser.memberRef,
    hasWishlist: member.wishlist.length > 0,
    hasExclusions: member.exclusions.length > 0,
    ...(member.isOrganizer && member.organizerContact ? { organizerContact: member.organizerContact } : {}),
  }));
  return delay({ members });
}
export async function getMe(groupId) {
  const me = ownMember(groupId);
  if (!me) throw new ApiError(404, 'NOT_FOUND', 'This group could not be found.');
  return delay({ ...me, wishlist: [...me.wishlist], exclusions: [...me.exclusions], winterWish: me.winterWish && { ...me.winterWish } });
}
export async function updateSettings(groupId, body) { const group = requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can change group settings.'); Object.assign(group, body); return delay({ group: { ...group, isOrganizer: true } }); }
export async function rotateInvite(groupId) { requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can update invites.'); return delay({ inviteToken: `${groupId}.MOCKGIFT42` }); }
export async function putWishlist(groupId, items) { const me = ownMember(groupId); if (!me) throw new ApiError(404, 'NOT_FOUND', 'This group could not be found.'); me.wishlist = [...items]; return delay({ wishlist: [...items] }); }
export async function putDelivery(groupId, preferences) { requireGroup(groupId); const me = ownMember(groupId); me.deliveryPreferences = preferences && { ...preferences }; return delay({ deliveryPreferences: me.deliveryPreferences }); }
export async function putGiftProgress(groupId, body) { const group = requireGroup(groupId); if (group.status !== 'REVEALING') throw new ApiError(409, 'INVALID_GROUP_STATE', 'The exchange is not in progress.'); const me = ownMember(groupId); if ('status' in body) { me.giftProgress = body.status; const recipientRef = state.assignments.get(groupId)?.[me.memberRef]; const recipient = memberList(groupId).find(item => item.memberRef === recipientRef); if (recipient) recipient.incomingGiftProgress = body.status; return delay({ giftProgress: me.giftProgress }); } me.giftReceived = body.received; return delay({ giftReceived: me.giftReceived }); }
export async function putOrganizerContact(groupId, contact) { requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can share a contact.'); ownMember(groupId).organizerContact = contact; return delay({ organizerContact: contact }); }
export async function putExclusions(groupId, excludedMemberRefs) { const me = ownMember(groupId); if (!me) throw new ApiError(404, 'NOT_FOUND', 'This group could not be found.'); me.exclusions = [...excludedMemberRefs]; return delay({ exclusions: [...me.exclusions] }); }
export async function putWish(groupId, body) {
  const me = ownMember(groupId); if (!me) throw new ApiError(404, 'NOT_FOUND', 'This group could not be found.');
  if ('text' in body) { me.winterWish = body.text === null ? null : { text: body.text, status: 'OPEN', createdAt: now() }; return delay({ winterWish: me.winterWish && { ...me.winterWish } }); }
  const wish = (state.wishes.get(groupId) ?? []).find(item => item.memberRef === body.memberRef);
  if (!wish) throw new ApiError(404, 'NOT_FOUND', 'That wish could not be found.');
  if (body.pledge && wish.status === 'PLEDGED') throw new ApiError(409, 'WISH_ALREADY_PLEDGED', 'Someone has already pledged this wish.');
  wish.status = body.pledge ? 'PLEDGED' : 'OPEN'; wish.pledgedByMe = body.pledge;
  return delay({ memberRef: body.memberRef, status: wish.status, pledgedByMe: wish.pledgedByMe });
}
export async function pledgeWish(groupId, memberRef, pledge) { return putWish(groupId, { memberRef, pledge }); }
export async function getWishes(groupId) { requireGroup(groupId); return delay({ wishes: state.wishes.get(groupId) ?? [] }); }
const kindnessLists = new Map();
function kindnessState(groupId) {
  const saved = kindnessLists.get(key(groupId));
  const tasks = saved?.tasks ?? KINDNESS_CHALLENGES.map(task => ({ id: task.id, title: task.title }));
  const completed = state.kindness.get(key(groupId)) ?? [];
  return { challenges: tasks.map(task => ({ challengeId: task.id, text: task.title, completed: completed.includes(task.id) })),
    completedChallengeIds: tasks.filter(task => completed.includes(task.id)).map(task => task.id), version: saved?.version ?? 0 };
}
export async function getKindness(groupId) { requireGroup(groupId); return delay(kindnessState(groupId)); }
export async function putKindness(groupId, tasks, version) {
  const group = requireGroup(groupId);
  if (group.status === 'COMPLETED') throw new ApiError(409, 'INVALID_GROUP_STATE', 'This exchange is complete.');
  if (kindnessState(groupId).version !== version) throw new ApiError(409, 'KINDNESS_CONFLICT', 'Your list changed. Refresh and try again.');
  kindnessLists.set(key(groupId), { tasks, version: version + 1 });
  return delay(kindnessState(groupId));
}
export async function completeChallenge(groupId, challengeId) {
  requireGroup(groupId);
  if (!kindnessState(groupId).challenges.some(task => task.challengeId === challengeId)) throw new ApiError(400, 'VALIDATION_ERROR', 'Invalid task.');
  const list = state.kindness.get(key(groupId)) ?? [];
  if (!list.includes(challengeId)) list.push(challengeId);
  state.kindness.set(key(groupId), list);
  return delay({ challengeId, completed: true, kindnessCompleted: list });
}
export async function deleteGroup(groupId) {
  const group = requireGroup(groupId);
  if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can delete this group.');
  if (group.status !== 'COMPLETED') throw new ApiError(409, 'INVALID_GROUP_STATE', 'Only completed groups can be deleted.');
  state.groups = state.groups.filter(item => item.groupId !== groupId);
  state.members.delete(groupId); state.assignments.delete(groupId); state.wishes.delete(groupId);
  state.rescue.delete(groupId); state.integrity.delete(groupId);
  return delay({ deleted: true });
}
export async function draw(groupId) {
  const group = requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can draw names.');
  if (group.status !== 'OPEN') throw new ApiError(409, 'GROUP_NOT_OPEN', 'The draw is no longer open.');
  if (state.drawConflicts.delete(groupId)) throw new ApiError(409, 'DRAW_CONFLICT', 'The group changed while drawing. Please retry.');
  const members = memberList(groupId); if (members.length < 3) throw new ApiError(422, 'NOT_ENOUGH_PARTICIPANTS', 'At least 3 people are needed to draw.');
  const assignments = findMatching(members);
  if (!assignments) throw new ApiError(422, 'NO_VALID_MATCHING', 'These exclusions make a draw impossible.');
  group.status = 'DRAWN'; group.drawVersion++;
  state.integrity.set(groupId, integrityReport(group, members));
  state.assignments.set(groupId, assignments);
  return delay({ drawVersion: group.drawVersion, status: group.status, integrityReport: state.integrity.get(groupId) });
}
export async function getIntegrity(groupId) { requireGroup(groupId); return delay({ integrityReport: state.integrity.get(groupId) ?? null }); }
// Kept as an explicit action. Route loading and prefetching must never call this.
export async function reveal(groupId) {
  const group = requireGroup(groupId); if (group.status === 'OPEN') throw new ApiError(409, 'NOT_DRAWN', 'The organizer has not drawn names yet.');
  const members = memberList(groupId); const recipientRef = state.assignments.get(groupId)?.[currentUser.memberRef];
  if (!recipientRef) throw new ApiError(404, 'NOT_FOUND', 'Your match could not be found.');
  if (group.status === 'DRAWN') group.status = 'REVEALING'; group.revealStartedAt ||= now();
  ownMember(groupId).matchRevealed = true;
  const member = members.find(item => item.memberRef === recipientRef);
  return delay({ drawVersion: group.drawVersion, recipientWithdrawn: !member, recipient: member ? { displayName: member.displayName, wishlist: member.wishlist ?? [], winterWishText: member.winterWish?.text ?? null, ...(member.deliveryPreferences ? { deliveryPreferences: member.deliveryPreferences } : {}), ...(member.giftReceived ? { giftReceived: true } : {}) } : null, budgetMin: group.budgetMin, budgetMax: group.budgetMax, ...(group.exchangeDate ? { exchangeDate: group.exchangeDate } : {}) });
}
export async function withdraw(groupId) {
  const group = requireGroup(groupId);
  if (group.status === 'COMPLETED') {
    const departing = ownMember(groupId);
    state.members.set(groupId, memberList(groupId).filter(member => member.memberRef !== departing.memberRef));
    return delay({ outcome: 'LEFT_COMPLETED', groupStatus: 'COMPLETED' });
  }
  if (isOrganizer(groupId)) throw new ApiError(409, 'ORGANIZER_CANNOT_WITHDRAW', 'The organizer cannot leave this group.');
  if (group.status === 'COMPLETED') throw new ApiError(409, 'INVALID_GROUP_STATE', 'This group is already complete.');
  const departing = ownMember(groupId);
  const members = memberList(groupId).filter(member => member.memberRef !== departing.memberRef);
  const withdrawn = state.withdrawnMembers.get(groupId) ?? new Set();
  withdrawn.add(departing.memberRef);
  state.withdrawnMembers.set(groupId, withdrawn);
  let outcome = 'REMOVED_BEFORE_DRAW';
  if (group.status === 'REVEALING') {
    outcome = 'FROZEN_RESCUE_CREATED';
    const orphanRef = state.assignments.get(groupId)?.[departing.memberRef];
    const orphan = members.find(member => member.memberRef === orphanRef);
    if (orphan) state.rescue.get(groupId).push({ taskId: `t_${newId()}`, type: 'ORPHANED_RECIPIENT', recipientDisplayName: orphan.displayName, status: 'OPEN', createdAt: now(), resolvedAt: null });
  } else if (group.status === 'DRAWN') {
    group.drawVersion++;
    const assignments = members.length >= 3 ? findMatching(members) : null;
    if (assignments) {
      outcome = 'REDRAWN';
      state.assignments.set(groupId, assignments);
      state.integrity.set(groupId, integrityReport(group, members));
    } else {
      outcome = 'DRAW_INVALIDATED';
      group.status = 'OPEN';
      state.assignments.delete(groupId);
      state.integrity.set(groupId, null);
    }
  }
  state.members.set(groupId, members);
  group.memberCount = members.length;
  return delay({ outcome, groupStatus: group.status, drawVersion: group.drawVersion });
}
export async function listRescueTasks(groupId) { requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can view rescue tasks.'); return delay({ tasks: state.rescue.get(groupId) ?? [] }); }
export async function resolveRescueTask(groupId, taskId) { requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can resolve rescue tasks.'); const task = (state.rescue.get(groupId) ?? []).find(item => item.taskId === taskId); if (!task) throw new ApiError(404, 'NOT_FOUND', 'That rescue task could not be found.'); task.status = 'RESOLVED'; task.resolvedAt ||= now(); return delay({ task }); }
export async function completeGroup(groupId) { const group = requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can complete this group.'); if (group.status !== 'REVEALING') throw new ApiError(409, 'INVALID_GROUP_STATE', 'This group is not ready to complete.'); group.status = 'COMPLETED'; return delay({ status: group.status }); }
