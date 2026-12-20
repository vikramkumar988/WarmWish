import { useState } from 'react';
import { Link, useNavigate, useOutletContext, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, Snowflake } from 'lucide-react';
import * as auth from '../services/auth.js';
import { LIMITS } from '../constants/limits.js';
import { Button, Card, Input } from './index.jsx';

export function AuthPage() {
  const [mode, setMode] = useState('login');
  const [form, setForm] = useState({ name: '', email: '', password: '', code: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [params] = useSearchParams();
  const nav = useNavigate();
  const { setUser } = useOutletContext();
  const change = e => setForm({ ...form, [e.target.name]: e.target.value });
  function switchMode(next) {
    setMode(next); setError(''); setNotice('');
    setForm(previous => ({ ...previous, password: '', code: '' }));
  }
  async function sendCode() {
    const result = await auth.requestPasswordReset(form.email);
    if (result.nextStep?.resetPasswordStep !== 'CONFIRM_RESET_PASSWORD_WITH_CODE') {
      throw new Error('Password reset could not be started. Please try again.');
    }
    switchMode('reset');
    setNotice('Enter the reset code sent to your registered email.');
  }
  async function submit(e) {
    e.preventDefault(); setError(''); setNotice(''); setBusy(true);
    try {
      if (mode === 'register') { await auth.register(form); switchMode('verify'); }
      else if (mode === 'verify') { await auth.verifyRegistration(form.email, form.code); switchMode('login'); }
      else if (mode === 'forgot') await sendCode();
      else if (mode === 'reset') {
        const result = await auth.confirmPasswordReset(form.email, form.code, form.password);
        if (result && !result.isPasswordReset) throw new Error('Password reset did not complete. Please try again.');
        switchMode('login'); setNotice('Password updated. Sign in with your new password.');
      } else {
        const result = await auth.login(form);
        if (!result.isSignedIn || !result.user) throw new Error('Sign-in did not complete. Please check your details.');
        setUser?.(result.user);
        const target = params.get('returnTo');
        nav(target?.startsWith('/') && !target.startsWith('//') ? target : '/groups', { replace: true });
      }
    } catch (err) { setError(err.message || 'Please try again.'); }
    finally { setBusy(false); }
  }
  async function resend() {
    setBusy(true); setError(''); setNotice('');
    try { await auth.requestPasswordReset(form.email); setNotice('A new reset code was requested.'); }
    catch (err) { setError(err.message || 'Could not request a new code.'); }
    finally { setBusy(false); }
  }
  const titles = { login: 'Welcome back.', register: 'Join the circle.', verify: 'Check your email.', forgot: 'Reset your password.', reset: 'Choose a new password.' };
  return <main className="auth-layout"><Card className="auth-card">
    <Link className="back-link" to="/"><ArrowLeft size={15}/> Back home</Link>
    <div className="eyebrow"><span/> WarmWish account</div><h1>{titles[mode]}</h1>
    <p>{mode === 'verify' ? 'Enter the confirmation code we sent you.' : mode === 'forgot' ? 'Enter your registered email to request a reset code.' : mode === 'reset' ? 'Enter your code and new password.' : 'Sign in to find your people and start something warm.'}</p>
    <form onSubmit={submit} className="stack-form">
      {mode === 'register' && <Input id="name" label="Your name" name="name" autoComplete="name" required maxLength={LIMITS.displayName.max} value={form.name} onChange={change}/>}
      <Input id="email" label="Email address" name="email" type="email" autoComplete="email" required readOnly={mode === 'reset' || mode === 'verify'} value={form.email} onChange={change}/>
      {(mode === 'verify' || mode === 'reset') && <Input id="code" label="Confirmation code" name="code" autoComplete="one-time-code" inputMode="numeric" required value={form.code} onChange={change}/>}
      {['login', 'register', 'reset'].includes(mode) && <Input id="password" label={mode === 'reset' ? 'New password' : 'Password'} name="password" type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} minLength={8} required value={form.password} onChange={change}/>}
      <Button type="submit" disabled={busy}>{busy ? 'One moment…' : ({ login: 'Sign in', register: 'Create account', verify: 'Verify email', forgot: 'Send reset code', reset: 'Update password' })[mode]} <ArrowRight size={16}/></Button>
    </form>
    {error && <p className="inline-error" role="alert">{error}</p>}
    {notice && <p className="success-copy" role="status">{notice}</p>}
    {mode === 'login' && <p className="auth-switch"><button onClick={() => switchMode('forgot')}>Forgot password?</button></p>}
    {mode === 'reset' && <p className="auth-switch"><button disabled={busy} onClick={resend}>Resend code</button></p>}
    {['login', 'register'].includes(mode) ? <p className="auth-switch">{mode === 'login' ? 'New to WarmWish?' : 'Already have an account?'} <button onClick={() => switchMode(mode === 'login' ? 'register' : 'login')}>{mode === 'login' ? 'Create an account' : 'Sign in'}</button></p>
      : <p className="auth-switch"><button onClick={() => switchMode('login')}>Back to sign in</button></p>}
  </Card><aside className="auth-aside"><Snowflake/><h2>There’s room<br/>for a little more <em>warmth.</em></h2><p>Private gift matches. Thoughtful wishes. A reason to reach out.</p></aside></main>;
}
