import { Amplify } from 'aws-amplify';
import { confirmSignUp, fetchAuthSession, getCurrentUser, signIn, signOut, signUp } from 'aws-amplify/auth';
import * as mock from './mockApi.js';

const mockMode = import.meta.env.VITE_USE_MOCK !== 'false';
let configured = false;
function configure() {
  if (configured || mockMode) return;
  const { VITE_COGNITO_USER_POOL_ID, VITE_COGNITO_CLIENT_ID } = import.meta.env;
  if (!VITE_COGNITO_USER_POOL_ID || !VITE_COGNITO_CLIENT_ID) throw new Error('Cognito is not configured yet. Add the User Pool ID and App Client ID to frontend/.env.local.');
  Amplify.configure({ Auth: { Cognito: { userPoolId: VITE_COGNITO_USER_POOL_ID, userPoolClientId: VITE_COGNITO_CLIENT_ID, loginWith: { email: true } } } });
  configured = true;
}
export async function register({ name, email, password }) { if (mockMode) { await mock.setMockIdentity({ displayName: name, memberRef: `mock-${btoa(email).replace(/[^a-z0-9]/gi, '').slice(0, 12)}` }); return { nextStep: { signUpStep: 'CONFIRM_SIGN_UP' } }; } configure(); return signUp({ username: email, password, options: { userAttributes: { email, name } } }); }
export async function verifyRegistration(email, code) { if (mockMode) return { isSignUpComplete: true }; configure(); return confirmSignUp({ username: email, confirmationCode: code }); }
export async function login({ email, password }) { if (mockMode) { await mock.setMockIdentity({ displayName: email.split('@')[0], memberRef: `mock-${btoa(email).replace(/[^a-z0-9]/gi, '').slice(0, 12)}` }); return { isSignedIn: true }; } configure(); return signIn({ username: email, password }); }
export async function logout() { if (mockMode) { await mock.clearMockIdentity(); return; } configure(); await signOut(); }
export async function currentUser() { if (mockMode) return mock.getMockIdentity(); configure(); try { return await getCurrentUser(); } catch { return null; } }
export async function idToken() { if (mockMode) return null; configure(); return (await fetchAuthSession()).tokens?.idToken?.toString() ?? null; }
