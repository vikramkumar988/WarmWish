import { fetchAuthSession } from 'aws-amplify/auth';
import * as mockApi from './mockApi.js';

export class ApiError extends Error {
  constructor(status, code, message, requestId = null, details = undefined) { super(message); this.name = 'ApiError'; this.status = status; this.code = code; this.requestId = requestId; this.details = details; }
}

// Mock API state is in memory; production must use the real API even if an env var is missing.
const USE_MOCK = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK !== 'false';
const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '');
let unauthorizedHandler = () => { window.location.assign('/auth'); };
export function setUnauthorizedHandler(handler) { unauthorizedHandler = handler; }

async function sendRequest(path, method, body, idToken) {
  return fetch(`${API_URL}${path}`, {
    method,
    headers: { ...(body === undefined ? {} : { 'Content-Type': 'application/json' }), ...(idToken ? { Authorization: `Bearer ${idToken}` } : {}) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
}

async function request(path, { method = 'GET', body } = {}) {
  if (USE_MOCK) {
    const mockFn = mockApi[path];
    if (typeof mockFn !== 'function') throw new Error(`No mock API handler for ${path}`);
    return mockFn(...(body ?? []));
  }
  if (!API_URL) throw new Error('VITE_API_URL is not configured.');
  const session = await fetchAuthSession();
  const idToken = session.tokens?.idToken?.toString();
  let response = await sendRequest(path, method, body, idToken);
  if (response.status === 401) {
    // A just-refreshed or rotated JWT can be rejected transiently; retry once with Cognito's latest token.
    try {
      const refreshedToken = (await fetchAuthSession({ forceRefresh: true })).tokens?.idToken?.toString();
      if (refreshedToken) response = await sendRequest(path, method, body, refreshedToken);
    } catch {
      // Preserve the original 401 and let the caller show the API error.
    }
  }
  if (response.status === 401) {
    if (!idToken) unauthorizedHandler();
    throw new ApiError(401, 'UNAUTHORIZED', idToken
      ? 'The API rejected your sign-in token. Your browser session was kept; try again, or sign out and back in if this continues.'
      : 'Your sign-in session is missing. Please sign in again.');
  }
  let payload;
  try { payload = await response.json(); } catch { payload = null; }
  if (!response.ok) {
    const error = payload?.error;
    throw new ApiError(response.status, error?.code ?? 'INTERNAL_ERROR', error?.message ?? 'Something went wrong.', error?.requestId, error?.details);
  }
  return payload?.data;
}

const encoded = value => encodeURIComponent(value);
const apiCall = (name, path, method = 'GET', body, mockArgs = []) => USE_MOCK ? mockApi[name](...mockArgs) : request(path, { method, body });

export const createGroup = body => apiCall('createGroup', '/groups', 'POST', body, [body]);
export const listGroups = () => apiCall('listGroups', '/groups');
export const getGroup = id => apiCall('getGroup', `/groups/${encoded(id)}`, 'GET', undefined, [id]);
export async function joinGroup(token, displayName) {
  const [id, inviteCode, ...extra] = token.trim().split('.');
  if (!id || !inviteCode || extra.length) throw new ApiError(400, 'VALIDATION_ERROR', 'Enter a valid invite token.');
  return USE_MOCK ? mockApi.joinGroup(token.trim(), displayName) : request(`/groups/${encoded(id)}/join`, { method: 'POST', body: { inviteCode, displayName } });
}
export const listMembers = id => apiCall('listMembers', `/groups/${encoded(id)}/members`, 'GET', undefined, [id]);
export const getMe = id => apiCall('getMe', `/groups/${encoded(id)}/me`, 'GET', undefined, [id]);
export const updateSettings = (id, body) => apiCall('updateSettings', `/groups/${encoded(id)}/settings`, 'PUT', body, [id, body]);
export const rotateInvite = id => apiCall('rotateInvite', `/groups/${encoded(id)}/invite`, 'POST', {}, [id]);
export const putWishlist = (id, items) => apiCall('putWishlist', `/groups/${encoded(id)}/wishlist`, 'PUT', { items }, [id, items]);
export const putDelivery = (id, preferences) => apiCall('putDelivery', `/groups/${encoded(id)}/delivery-preferences`, 'PUT', { preferences }, [id, preferences]);
export const putGiftProgress = (id, body) => apiCall('putGiftProgress', `/groups/${encoded(id)}/gift-progress`, 'PUT', body, [id, body]);
export const putOrganizerContact = (id, contact) => apiCall('putOrganizerContact', `/groups/${encoded(id)}/delivery-preferences`, 'PUT', { organizerContact: contact }, [id, contact]);
export const putExclusions = (id, excludedMemberRefs) => apiCall('putExclusions', `/groups/${encoded(id)}/exclusions`, 'PUT', { excludedMemberRefs }, [id, excludedMemberRefs]);
export const putWish = (id, body) => apiCall('putWish', `/groups/${encoded(id)}/wish`, 'PUT', body, [id, body]);
export const pledgeWish = (id, memberRef, pledge) => putWish(id, { memberRef, pledge });
export const getWishes = id => apiCall('getWishes', `/groups/${encoded(id)}/wishes`, 'GET', undefined, [id]);
export const getKindness = id => apiCall('getKindness', `/groups/${encoded(id)}/kindness`, 'GET', undefined, [id]);
export const putKindness = (id, tasks, version) => apiCall('putKindness', `/groups/${encoded(id)}/kindness`, 'PUT', { tasks, version }, [id, tasks, version]);
export const completeChallenge = (id, challengeId) => apiCall('completeChallenge', `/groups/${encoded(id)}/kindness`, 'POST', { challengeId }, [id, challengeId]);
export const draw = id => apiCall('draw', `/groups/${encoded(id)}/draw`, 'POST', {}, [id]);
export async function simulateScenario(id, scenario) {
  if (!USE_MOCK) throw new Error('Mock scenarios are available only when VITE_USE_MOCK is enabled.');
  return mockApi.simulateScenario(id, scenario);
}
export const getIntegrity = id => apiCall('getIntegrity', `/groups/${encoded(id)}/integrity`, 'GET', undefined, [id]);
export const reveal = id => apiCall('reveal', `/groups/${encoded(id)}/reveal`, 'GET', undefined, [id]);
export const withdraw = id => apiCall('withdraw', `/groups/${encoded(id)}/withdraw`, 'POST', {}, [id]);
export const deleteGroup = id => apiCall('deleteGroup', `/groups/${encoded(id)}`, 'DELETE', undefined, [id]);
export const listRescueTasks = id => apiCall('listRescueTasks', `/groups/${encoded(id)}/rescue-tasks`, 'GET', undefined, [id]);
export const resolveRescueTask = (id, taskId) => apiCall('resolveRescueTask', `/groups/${encoded(id)}/rescue-tasks/${encoded(taskId)}/resolve`, 'POST', {}, [id, taskId]);
export const completeGroup = id => apiCall('completeGroup', `/groups/${encoded(id)}/complete`, 'POST', {}, [id]);
