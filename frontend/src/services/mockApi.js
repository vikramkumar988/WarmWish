const delay = (value, ms = 130) => new Promise(resolve => setTimeout(() => resolve(structuredClone(value)), ms));
const state = { groups: [], members: new Map(), me: new Map(), wishes: new Map(), kindness: new Map(), rescue: new Map(), integrity: new Map(), assignments: new Map() };
let currentUser = { displayName: 'A winter friend', memberRef: 'mock-member-0001' };
const key = (groupId, user = currentUser.memberRef) => `${groupId}:${user}`;
const get = (groupId) => state.groups.find(group => group.groupId === groupId);
const requireGroup = groupId => { const group = get(groupId); if (!group) throw new ApiError(404, 'NOT_FOUND', 'This group could not be found.'); return group; };
const isOrganizer = groupId => state.me.get(groupId)?.isOrganizer ?? false;
const memberList = groupId => state.members.get(groupId) ?? [];
const newId = () => crypto.randomUUID().replaceAll('-', '').slice(0, 16);
const now = () => new Date().toISOString();

export class ApiError extends Error {
  constructor(status, code, message, details) { super(message); this.name = 'ApiError'; this.status = status; this.code = code; this.details = details; }
}

export async function createGroup({ groupName, budgetMin, budgetMax, displayName }) {
  const groupId = newId();
  const inviteToken = `${groupId}.MOCKGIFT42`;
  const me = { memberRef: currentUser.memberRef, displayName, isOrganizer: true, wishlist: [], exclusions: [], winterWish: null };
  const group = { groupId, groupName, budgetMin, budgetMax, status: 'OPEN', drawVersion: 0, revealStartedAt: null, createdAt: now(), isOrganizer: true, memberCount: 1, openRescueTasks: 0 };
  state.groups.push(group); state.me.set(groupId, me); state.members.set(groupId, [{ ...me, isMe: true, hasWishlist: false, hasExclusions: false }]);
  state.wishes.set(groupId, []); state.kindness.set(key(groupId), []); state.rescue.set(groupId, []);
  return delay({ group, inviteToken });
}

export async function listGroups() { return delay({ groups: state.groups.map(({ groupId, groupName, status, isOrganizer }) => ({ groupId, groupName, status, isOrganizer })) }); }
export async function getGroup(groupId) { const group = requireGroup(groupId); return delay({ ...group }); }
export async function joinGroup(token, displayName) {
  const [groupId, inviteCode, ...rest] = token.split('.');
  const group = get(groupId);
  if (!group || rest.length || inviteCode !== 'MOCKGIFT42') throw new ApiError(404, 'INVALID_INVITE', 'That invite link is invalid or has expired.');
  if (group.status !== 'OPEN') throw new ApiError(409, 'GROUP_NOT_OPEN', 'This group is no longer accepting members.');
  if (memberList(groupId).some(member => member.isMe)) throw new ApiError(409, 'ALREADY_MEMBER', 'You already joined this group.');
  if (memberList(groupId).length >= 40) throw new ApiError(409, 'GROUP_FULL', 'This group is full.');
  currentUser = { displayName, memberRef: `mock-${newId()}` };
  const me = { memberRef: currentUser.memberRef, displayName, isOrganizer: false, wishlist: [], exclusions: [], winterWish: null };
  state.me.set(groupId, me); state.members.set(groupId, [...memberList(groupId), { ...me, isMe: true, hasWishlist: false, hasExclusions: false }]); group.memberCount++;
  return delay({ group: { ...group } });
}
export async function setMockIdentity({ displayName, memberRef }) { currentUser = { displayName, memberRef }; return delay({ ...currentUser }); }
export async function listMembers(groupId) { requireGroup(groupId); return delay({ members: memberList(groupId) }); }
export async function getMe(groupId) { requireGroup(groupId); const me = state.me.get(groupId); if (!me) throw new ApiError(404, 'NOT_FOUND', 'This group could not be found.'); return delay({ ...me, wishlist: [...me.wishlist], exclusions: [...me.exclusions], winterWish: me.winterWish && { ...me.winterWish } }); }
export async function updateSettings(groupId, body) { const group = requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can change group settings.'); Object.assign(group, body); return delay({ group: { ...group } }); }
export async function rotateInvite(groupId) { requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can update invites.'); return delay({ inviteToken: `${groupId}.MOCKGIFT42` }); }
export async function putWishlist(groupId, items) { const me = state.me.get(groupId); if (!me) throw new ApiError(404, 'NOT_FOUND', 'This group could not be found.'); me.wishlist = [...items]; memberList(groupId).forEach(member => { if (member.isMe) member.hasWishlist = items.length > 0; }); return delay({ wishlist: [...items] }); }
export async function putExclusions(groupId, excludedMemberRefs) { const me = state.me.get(groupId); if (!me) throw new ApiError(404, 'NOT_FOUND', 'This group could not be found.'); me.exclusions = [...excludedMemberRefs]; memberList(groupId).forEach(member => { if (member.isMe) member.hasExclusions = excludedMemberRefs.length > 0; }); return delay({ exclusions: [...excludedMemberRefs] }); }
export async function putWish(groupId, body) {
  const me = state.me.get(groupId); if (!me) throw new ApiError(404, 'NOT_FOUND', 'This group could not be found.');
  if ('text' in body) { me.winterWish = body.text === null ? null : { text: body.text, status: 'OPEN', createdAt: now() }; return delay({ winterWish: me.winterWish && { ...me.winterWish } }); }
  const wish = (state.wishes.get(groupId) ?? []).find(item => item.memberRef === body.memberRef);
  if (!wish) throw new ApiError(404, 'NOT_FOUND', 'That wish could not be found.');
  if (body.pledge && wish.status === 'PLEDGED') throw new ApiError(409, 'WISH_ALREADY_PLEDGED', 'Someone has already pledged this wish.');
  wish.status = body.pledge ? 'PLEDGED' : 'OPEN'; wish.pledgedByMe = body.pledge;
  return delay({ memberRef: body.memberRef, status: wish.status, pledgedByMe: wish.pledgedByMe });
}
export async function pledgeWish(groupId, memberRef, pledge) { return putWish(groupId, { memberRef, pledge }); }
export async function getWishes(groupId) { requireGroup(groupId); return delay({ wishes: state.wishes.get(groupId) ?? [] }); }
export async function getKindness(groupId) { requireGroup(groupId); return delay({ completedChallengeIds: state.kindness.get(key(groupId)) ?? [] }); }
export async function completeChallenge(groupId, challengeId) { requireGroup(groupId); const list = state.kindness.get(key(groupId)) ?? []; if (!list.includes(challengeId)) list.push(challengeId); state.kindness.set(key(groupId), list); return delay({ completedChallengeIds: list }); }
export async function draw(groupId) {
  const group = requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can draw names.');
  if (group.status !== 'OPEN') throw new ApiError(409, 'GROUP_NOT_OPEN', 'The draw is no longer open.');
  const members = memberList(groupId); if (members.length < 3) throw new ApiError(422, 'NOT_ENOUGH_PARTICIPANTS', 'At least 3 people are needed to draw.');
  if (members.some(member => member.exclusions?.length >= members.length - 1)) throw new ApiError(422, 'NO_VALID_MATCHING', 'These exclusions make a draw impossible.');
  group.status = 'DRAWN'; group.drawVersion++;
  state.integrity.set(groupId, { drawVersion: group.drawVersion, generatedAt: now(), participantCount: members.length, checks: { noSelfAssignments: true, exclusionsRespected: true, everyGiverHasOneRecipient: true, everyRecipientAppearsOnce: true, noPartialAssignments: true, savedAtomically: true } });
  state.assignments.set(groupId, Object.fromEntries(members.map((member, index) => [member.memberRef, members[(index + 1) % members.length].memberRef])));
  return delay({ drawVersion: group.drawVersion, status: group.status, integrityReport: state.integrity.get(groupId) });
}
export async function getIntegrity(groupId) { requireGroup(groupId); return delay({ integrityReport: state.integrity.get(groupId) ?? null }); }
// Kept as an explicit action. Route loading and prefetching must never call this.
export async function reveal(groupId) {
  const group = requireGroup(groupId); if (group.status === 'OPEN') throw new ApiError(409, 'NOT_DRAWN', 'The organizer has not drawn names yet.');
  const members = memberList(groupId); const recipientRef = state.assignments.get(groupId)?.[currentUser.memberRef];
  if (!recipientRef) throw new ApiError(404, 'NOT_FOUND', 'Your match could not be found.');
  group.status = 'REVEALING'; group.revealStartedAt ||= now();
  const member = members.find(item => item.memberRef === recipientRef);
  return delay({ drawVersion: group.drawVersion, recipientWithdrawn: !member, recipient: member ? { displayName: member.displayName, wishlist: member.wishlist ?? [], winterWishText: member.winterWish?.text ?? null } : null, budgetMin: group.budgetMin, budgetMax: group.budgetMax });
}
export async function withdraw(groupId) { const group = requireGroup(groupId); if (isOrganizer(groupId)) throw new ApiError(409, 'ORGANIZER_CANNOT_WITHDRAW', 'The organizer cannot leave this group.'); const outcome = group.status === 'REVEALING' ? 'FROZEN_RESCUE_CREATED' : group.status === 'DRAWN' ? 'REDRAWN' : 'REMOVED_BEFORE_DRAW'; group.status = group.status === 'DRAWN' ? 'OPEN' : group.status; group.memberCount = Math.max(0, group.memberCount - 1); return delay({ outcome, groupStatus: group.status, drawVersion: group.drawVersion }); }
export async function listRescueTasks(groupId) { requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can view rescue tasks.'); return delay({ tasks: state.rescue.get(groupId) ?? [] }); }
export async function resolveRescueTask(groupId, taskId) { const task = (state.rescue.get(groupId) ?? []).find(item => item.taskId === taskId); if (!task) throw new ApiError(404, 'NOT_FOUND', 'That rescue task could not be found.'); task.status = 'RESOLVED'; task.resolvedAt ||= now(); return delay({ task }); }
export async function completeGroup(groupId) { const group = requireGroup(groupId); if (!isOrganizer(groupId)) throw new ApiError(403, 'FORBIDDEN', 'Only the organizer can complete this group.'); if (group.status !== 'REVEALING') throw new ApiError(409, 'INVALID_GROUP_STATE', 'This group is not ready to complete.'); group.status = 'COMPLETED'; return delay({ status: group.status }); }
