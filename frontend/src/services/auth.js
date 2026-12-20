import { Amplify } from 'aws-amplify';
import { confirmSignUp, confirmResetPassword, fetchAuthSession, getCurrentUser, resetPassword, signIn, signOut, signUp } from 'aws-amplify/auth';
import * as mock from './mockApi.js';

// Mock identity lives only in memory, so never enable it in a production build.
const mockMode = import.meta.env.DEV && import.meta.env.VITE_USE_MOCK !== 'false';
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
export async function requestPasswordReset(email) {
  if (mockMode) return { nextStep: { resetPasswordStep: 'CONFIRM_RESET_PASSWORD_WITH_CODE' } };
  configure(); return resetPassword({ username: email });
}
export async function confirmPasswordReset(email, code, password) {
  if (mockMode) return;
  configure(); return confirmResetPassword({ username: email, confirmationCode: code, newPassword: password });
}
export async function login({ email, password }) {
  if (mockMode) {
    await mock.setMockIdentity({ displayName: email.split('@')[0], memberRef: `mock-${btoa(email).replace(/[^a-z0-9]/gi, '').slice(0, 12)}` });
    return { isSignedIn: true, user: await mock.getMockIdentity() };
  }

  configure();
  const result = await signIn({ username: email, password });
  if (!result.isSignedIn) return result;

  // Wait for Cognito tokens and user storage before the router enters protected pages.
  const session = await fetchAuthSession();
  if (!session.tokens?.idToken) throw new Error('Sign-in completed, but the session is not ready yet. Please try again.');
  return { ...result, user: await getCurrentUser() };
}
export async function logout() { if (mockMode) { await mock.clearMockIdentity(); return; } configure(); await signOut(); }
export async function currentUser() {
  if (mockMode) return mock.getMockIdentity();
  try {
    configure();
    const session = await fetchAuthSession();
    if (!session.tokens?.idToken) return null;
    return await getCurrentUser();
  } catch {
    return null;
  }
}
export async function idToken() { if (mockMode) return null; configure(); return (await fetchAuthSession()).tokens?.idToken?.toString() ?? null; }
