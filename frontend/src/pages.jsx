import { useEffect, useState } from 'react';
import { Link, Navigate, Outlet, useLocation, useNavigate, useOutletContext, useParams, useSearchParams } from 'react-router-dom';
import confetti from 'canvas-confetti';
import { ArrowLeft, ArrowRight, Check, Copy, Gift, Heart, LogOut, Plus, Snowflake, Trash2 } from 'lucide-react';
import * as auth from './services/auth.js';
import * as api from './services/api.js';
import { KINDNESS_CHALLENGES } from './constants/kindness.js';
import { LIMITS } from './constants/limits.js';
import { Button, Card, EmptyState, ErrorState, GiftBox, Input, Modal, SnowFall, Spinner, StatusBadge, Stepper } from './components/index.jsx';

const INTEGRITY_ITEMS = [
  ['noSelfAssignments', 'No self assignments'],
  ['exclusionsRespected', 'Exclusions respected'],
  ['everyGiverHasOneRecipient', 'Every giver has one recipient'],
  ['everyRecipientAppearsOnce', 'Every recipient appears once'],
  ['noPartialAssignments', 'No partial assignments'],
  ['savedAtomically', 'Saved atomically'],
];

function drawErrorMessage(error) {
  const messages = {
    NO_VALID_MATCHING: 'These exclusions do not allow a fair draw. Ask members to review their exclusions, then try again.',
    NOT_ENOUGH_PARTICIPANTS: 'At least three active members are needed before names can be drawn.',
    DRAW_CONFLICT: 'The group changed while the draw was being saved. We refreshed its status; retry if it is still open.',
  };
  return messages[error.code] || error.message || 'The draw could not be completed. Please try again.';
}

function withdrawalOutcomeMessage(outcome) {
  const messages = {
    REMOVED_BEFORE_DRAW: 'You left the group before names were drawn.',
    REDRAWN: 'You left the group. The draw was refreshed for everyone.',
    DRAW_INVALIDATED: 'You left the group. The host can review the group and draw again.',
    FROZEN_RESCUE_CREATED: 'You left after the reveal began. The host will arrange any needed rescue gift.',
  };
  return messages[outcome] || 'You left the group.';
}

function wishErrorMessage(error) {
  if (error.code === 'WISH_ALREADY_PLEDGED') return 'This wish was just pledged by someone else. Refresh the list to see its current status.';
  return error.message || 'Your wish could not be saved. Please try again.';
}

export function Shell() {
  const [user, setUser] = useState(undefined); const [sessionError, setSessionError] = useState(''); const location = useLocation(); const navigate = useNavigate();
  const loadUser = async () => { setSessionError(''); try { setUser(await auth.currentUser()); } catch (error) { setSessionError(error.message || 'Your session could not be checked. Please try again.'); } };
  useEffect(() => { loadUser();
  }, []);
  const mock = import.meta.env.VITE_USE_MOCK !== 'false';
  if (!mock && user === undefined && sessionError) return <div className="app-loading"><ErrorState title="Session unavailable" message={sessionError} onRetry={loadUser} /></div>;
  if (!mock && user === undefined) return <div className="app-loading"><Spinner label="Warming things up" /></div>;
  const signOut = async () => { await auth.logout(); setUser(null); navigate('/'); };
  return <div className="app-shell"><SnowFall /><header className="app-header"><Link className="brand" to="/"><span className="brand-mark"><Gift size={18} /></span>WarmWish</Link><nav><Link to="/groups">My groups</Link>{user ? <button className="nav-user" onClick={signOut}><LogOut size={15}/> Sign out</button> : <Link className="nav-user" to={`/auth?returnTo=${encodeURIComponent(location.pathname + location.search)}`}>Sign in</Link>}</nav></header><Outlet context={{ user, setUser }} /></div>;
}

export function Protected() { const location = useLocation(); const [user, setUser] = useState(undefined); const [sessionError, setSessionError] = useState(''); const loadUser = async () => { setSessionError(''); try { setUser(await auth.currentUser()); } catch (error) { setSessionError(error.message || 'Your session could not be checked. Please try again.'); } }; useEffect(() => { loadUser();
}, []); if (sessionError) return <div className="app-loading"><ErrorState title="Session unavailable" message={sessionError} onRetry={loadUser} /></div>; if (user === undefined) return <div className="app-loading"><Spinner /></div>; return user ? <Outlet /> : <Navigate to={`/auth?returnTo=${encodeURIComponent(location.pathname + location.search)}`} replace />; }

export function Landing() { return <main className="page-shell"><SnowFall/><section className="hero"><div className="hero-copy"><div className="eyebrow"><span/> A kinder kind of Secret Santa</div><h1>Make someone’s<br/><em>winter warmer.</em></h1><p className="hero-lede">Bring your people a little closer with thoughtful gifts, private wishes, and small acts of kindness.</p><div className="hero-actions"><Button as={Link} to="/groups/new">Start a group <ArrowRight size={17}/></Button><a className="text-link" href="#how-it-works">Explore WarmWish</a></div><div className="trust-note"><Heart size={16}/> Your gift match stays yours alone.</div></div><div className="hero-art" aria-label="A wrapped winter gift" role="img"><div className="halo"/><div className="sparkle sparkle-one">✦</div><div className="sparkle sparkle-two">✧</div><div className="gift-card"><div className="gift-bow"><i/><i/></div><div className="gift-lid"/><div className="gift-box"><span className="gift-ribbon"/><span className="gift-ribbon vertical"/><span className="gift-stamp">for you<br/><b>with care</b></span></div><div className="gift-shadow"/></div><div className="floating-note"><Heart size={15} fill="currentColor"/> A thoughtful surprise</div><span className="art-caption">A little joy, wrapped just for you</span></div></section><section className="how-section" id="how-it-works"><div className="section-heading"><span className="eyebrow">The lovely little plan</span><h2>Good things happen when we <em>show up.</em></h2><p>Gather, share a few wishes, and make someone's winter warmer.</p></div><div className="steps-grid">{[['01','Gather your people','Create a group, set a comfy budget, and invite your friends with one link.'],['02','Share a few wishes','Add gift ideas and gentle exclusions so every surprise feels just right.'],['03','Make winter warmer','Reveal your match privately, then pass a little kindness along.']].map(([n,title,desc])=><Card className="step-card" key={n}><span className="step-number">{n}</span><span className="step-icon"><Gift size={21}/></span><h3>{title}</h3><p>{desc}</p></Card>)}</div></section></main>; }

export function AuthPage() {
  const [mode, setMode] = useState('login'); const [form, setForm] = useState({ name: '', email: '', password: '', code: '' }); const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [params] = useSearchParams(); const nav = useNavigate(); const { setUser } = useOutletContext();
  const change = e => setForm({ ...form, [e.target.name]: e.target.value });
  async function submit(e) { e.preventDefault(); setError(''); setBusy(true); try { if (mode === 'register') { await auth.register(form); setMode('verify'); } else if (mode === 'verify') { await auth.verifyRegistration(form.email, form.code); setMode('login'); } else { const result = await auth.login(form); if (!result.isSignedIn) { const step = result.nextStep?.signInStep; setError(step ? `Sign-in needs another step (${step.replaceAll('_', ' ').toLowerCase()}). Please complete that verification.` : 'Sign-in did not complete. Please check your details and try again.'); return; } if (!result.user) throw new Error('Sign-in succeeded, but your account session is not ready. Please try again.'); setUser?.(result.user); nav(params.get('returnTo') || '/groups', { replace: true }); } } catch (err) { setError(err.message || 'Please try again.'); } finally { setBusy(false); } }
  return <main className="auth-layout"><Card className="auth-card"><Link className="back-link" to="/"><ArrowLeft size={15}/> Back home</Link><div className="eyebrow"><span/> {mode === 'verify' ? 'One quick check' : 'A little winter magic'}</div><h1>{mode === 'verify' ? 'Check your email.' : mode === 'register' ? 'Join the circle.' : 'Welcome back.'}</h1><p>{mode === 'verify' ? 'Enter the confirmation code we sent you.' : 'Sign in to find your people and start something warm.'}</p><form onSubmit={submit} className="stack-form">{mode === 'register' && <Input id="name" label="Your name" name="name" autoComplete="name" required maxLength={LIMITS.displayName.max} value={form.name} onChange={change}/>}<Input id="email" label="Email address" name="email" type="email" autoComplete="email" required value={form.email} onChange={change}/>{mode === 'verify' ? <Input id="code" label="Confirmation code" name="code" inputMode="numeric" required value={form.code} onChange={change}/> : <Input id="password" label="Password" name="password" type="password" autoComplete={mode === 'register' ? 'new-password' : 'current-password'} minLength={8} required value={form.password} onChange={change}/>}<Button type="submit" disabled={busy}>{busy ? 'One moment…' : mode === 'verify' ? 'Verify email' : mode === 'register' ? 'Create account' : 'Sign in'} <ArrowRight size={16}/></Button></form>{error && <p className="inline-error" role="alert">{error}</p>}{mode !== 'verify' && <p className="auth-switch">{mode === 'login' ? 'New to WarmWish?' : 'Already have an account?'} <button onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError(''); }}>{mode === 'login' ? 'Create an account' : 'Sign in'}</button></p>}</Card><aside className="auth-aside"><Snowflake/><h2>There’s room<br/>for a little more <em>warmth.</em></h2><p>Private gift matches. Thoughtful wishes. A reason to reach out.</p><span>Made for the moments that bring us closer.</span></aside></main>;
}

function PageFrame({ title, subtitle, children }) { return <main className="content-wrap"><div className="page-heading"><span className="eyebrow"><span/> Your winter circle</span><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>{children}</main>; }
function useAsync(load, deps) { const [data,setData]=useState(null); const [error,setError]=useState(''); const [busy,setBusy]=useState(true); const refresh=async()=>{setBusy(true);setError('');try{setData(await load());}catch(e){setError(e.message || 'Something went wrong. Please try again.');}finally{setBusy(false);}}; useEffect(()=>{refresh(); // eslint-disable-next-line react-hooks/exhaustive-deps -- this hook intentionally accepts the caller's dependency list.
},deps); return {data,error,busy,refresh,setData}; }

export function GroupsPage() { const {data,error,busy,refresh}=useAsync(()=>api.listGroups(),[]); const location=useLocation(); return <PageFrame title="Your groups" subtitle="Your winter celebrations, all in one place.">{location.state?.notice&&<p className="success-copy" role="status">{location.state.notice}</p>}<div className="toolbar"><span>{data?.groups?.length ?? 0} circles</span><div><Button as={Link} to="/join" variant="quiet">Join with invite</Button><Button as={Link} to="/groups/new"><Plus size={16}/> Create group</Button></div></div>{busy?<Spinner/>:error?<ErrorState message={error} onRetry={refresh}/>:!data?.groups?.length?<EmptyState title="Your first winter circle starts here.">Create a group and invite your favourite people to join.</EmptyState>:<div className="group-grid">{data.groups.map(group=><Link to={`/groups/${group.groupId}`} className="group-card card" key={group.groupId}><div className="group-card-top"><span className="mini-gift"><Gift/></span><StatusBadge status={group.status}/></div><h2>{group.groupName}</h2><p>{group.isOrganizer?'You’re hosting this exchange':'You’re part of this exchange'}</p><span className="card-arrow">Open circle <ArrowRight size={15}/></span></Link>)}</div>}</PageFrame>; }

export function CreateGroupPage() { const nav=useNavigate(); const [form,setForm]=useState({groupName:'',budgetMin:'300',budgetMax:'700',displayName:'',exchangeDate:''}); const [result,setResult]=useState(null); const [error,setError]=useState(''); const [busy,setBusy]=useState(false); const change=e=>setForm({...form,[e.target.name]:e.target.value}); async function submit(e){e.preventDefault();setBusy(true);setError('');try{setResult(await api.createGroup({...form,budgetMin:Number(form.budgetMin),budgetMax:Number(form.budgetMax),exchangeDate:form.exchangeDate||null}));}catch(err){setError(err.message);}finally{setBusy(false);}} const copy=async value=>navigator.clipboard?.writeText(value); if(result)return <PageFrame title="Your circle is ready." subtitle="Save this invite now. It is shown only once."><Card className="form-card invite-card"><span className="mini-gift"><Gift/></span><h2>{result.group.groupName}</h2><label className="field"><span>Invite token</span><div className="copy-field"><input readOnly value={result.inviteToken}/><button onClick={()=>copy(result.inviteToken)} aria-label="Copy invite token"><Copy size={17}/></button></div></label><p className="callout">Keep this somewhere safe. You won't see it again, but you can rotate it later.</p><Button onClick={()=>nav(`/groups/${result.group.groupId}`)}>Open your group <ArrowRight size={16}/></Button></Card></PageFrame>; return <PageFrame title="Start a winter circle." subtitle="A thoughtful exchange starts with a few simple details."><Card className="form-card"><form onSubmit={submit} className="stack-form"><Input id="groupName" label="Group name" name="groupName" required minLength={3} maxLength={60} placeholder="The cosy crew" value={form.groupName} onChange={change}/><Input id="displayName" label="Your name in the group" name="displayName" required maxLength={40} value={form.displayName} onChange={change}/><div className="two-fields"><Input id="budgetMin" label="Minimum budget (₹)" name="budgetMin" type="number" min="0" max="100000" required value={form.budgetMin} onChange={change}/><Input id="budgetMax" label="Maximum budget (₹)" name="budgetMax" type="number" min="0" max="100000" required value={form.budgetMax} onChange={change}/></div><Input id="exchangeDate" label="Exchange date (optional)" name="exchangeDate" type="date" value={form.exchangeDate} onChange={change}/>{error&&<p className="inline-error" role="alert">{error}</p>}<Button type="submit" disabled={busy}>{busy?'Creating…':'Create group'} <ArrowRight size={16}/></Button></form></Card></PageFrame>; }

export function JoinPage() { const [params]=useSearchParams(); const [token,setToken]=useState(params.get('token')||''); const [displayName,setName]=useState(''); const [error,setError]=useState(''); const [busy,setBusy]=useState(false); const nav=useNavigate(); async function submit(e){e.preventDefault();setBusy(true);setError('');try{const result=await api.joinGroup(token,displayName);nav(`/groups/${result.group.groupId}`);}catch(e){const map={INVALID_INVITE:'That invite link is invalid or expired.',GROUP_NOT_OPEN:'This group is no longer accepting members.',ALREADY_MEMBER:'You already joined this group.',GROUP_FULL:'This group is full.'};setError(map[e.code]||e.message);}finally{setBusy(false);}} return <PageFrame title="You’re invited." subtitle="Add your name and step into the circle."><Card className="form-card"><form onSubmit={submit} className="stack-form"><Input id="inviteToken" label="Invite token" required value={token} onChange={e=>setToken(e.target.value)} placeholder="groupId.inviteCode"/><Input id="joinName" label="Your name in the group" required maxLength={40} value={displayName} onChange={e=>setName(e.target.value)}/>{error&&<p className="inline-error" role="alert">{error}</p>}<Button type="submit" disabled={busy}>{busy?'Joining…':'Join the group'} <ArrowRight size={16}/></Button></form></Card></PageFrame>; }

export function DashboardPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { data: group, error, busy, refresh } = useAsync(() => api.getGroup(id), [id]);
  const members = useAsync(() => api.listMembers(id), [id]);
  const integrity = useAsync(() => api.getIntegrity(id), [id]);
  const rescue = useAsync(
    () => group?.isOrganizer && group.status === 'REVEALING' ? api.listRescueTasks(id) : Promise.resolve({ tasks: [] }),
    [id, group?.isOrganizer, group?.status],
  );
  const [notice, setNotice] = useState('');
  const [modal, setModal] = useState('');
  const [settings, setSettings] = useState(null);
  const [settingsError, setSettingsError] = useState('');
  const [settingsBusy, setSettingsBusy] = useState(false);
  const [drawBusy, setDrawBusy] = useState(false);
  const [drawError, setDrawError] = useState('');
  const [withdrawBusy, setWithdrawBusy] = useState(false);
  const [withdrawError, setWithdrawError] = useState('');
  const [taskBusy, setTaskBusy] = useState('');
  const [rescueError, setRescueError] = useState('');
  const [completeBusy, setCompleteBusy] = useState(false);

  function openSettings() {
    setSettings({ groupName: group.groupName, budgetMin: String(group.budgetMin), budgetMax: String(group.budgetMax), exchangeDate: group.exchangeDate || '' });
    setSettingsError('');
    setModal('settings');
  }

  async function saveSettings(event) {
    event.preventDefault();
    const budgetMin = Number(settings.budgetMin);
    const budgetMax = Number(settings.budgetMax);
    if (!Number.isInteger(budgetMin) || !Number.isInteger(budgetMax) || budgetMin < 0 || budgetMax > 100000 || budgetMin > budgetMax) {
      setSettingsError('Enter whole-number budgets where the minimum is no greater than the maximum.');
      return;
    }
    setSettingsBusy(true);
    setSettingsError('');
    try {
      await api.updateSettings(id, { groupName: settings.groupName.trim(), budgetMin, budgetMax, exchangeDate: settings.exchangeDate || null });
      setModal('');
      await refresh();
      setNotice('Group settings saved.');
    } catch (saveError) {
      setSettingsError(saveError.message);
    } finally {
      setSettingsBusy(false);
    }
  }

  async function doDraw() {
    setDrawBusy(true);
    setDrawError('');
    try {
      await api.draw(id);
      await refresh();
      await integrity.refresh();
      setNotice('The names are drawn. Your circle is ready to reveal.');
    } catch (drawError) {
      setDrawError(drawErrorMessage(drawError));
      if (drawError.code === 'DRAW_CONFLICT') {
        await Promise.all([refresh(), members.refresh(), integrity.refresh()]);
      }
    } finally {
      setDrawBusy(false);
    }
  }

  if (busy) return <PageFrame title="Opening your circle"><Spinner /></PageFrame>;
  if (error) return <PageFrame title="Circle unavailable"><ErrorState message={error} onRetry={refresh} /></PageFrame>;
  if (members.busy) return <PageFrame title="Opening your circle"><Spinner label="Gathering your circle" /></PageFrame>;
  if (members.error) return <PageFrame title="Members unavailable"><ErrorState message={members.error} onRetry={members.refresh} /></PageFrame>;

  const roster = members.data?.members || [];
  const report = integrity.data?.integrityReport;
  const canDraw = group.status === 'OPEN' && roster.length >= 3;
  const integrityChecks = report?.checks || {};
  const rescueTasks = rescue.data?.tasks || [];
  async function leaveGroup() {
    setWithdrawBusy(true);
    setWithdrawError('');
    try {
      const result = await api.withdraw(id);
      navigate('/groups', { replace: true, state: { notice: withdrawalOutcomeMessage(result.outcome) } });
    } catch (withdrawError) {
      setWithdrawError(withdrawError.message || 'Could not leave this group. Please try again.');
    } finally {
      setWithdrawBusy(false);
    }
  }
  async function resolveTask(taskId) {
    setTaskBusy(taskId);
    setRescueError('');
    try { await api.resolveRescueTask(id, taskId); await rescue.refresh(); }
    catch (taskError) { setRescueError(taskError.message || 'Could not update this rescue task.'); }
    finally { setTaskBusy(''); }
  }
  async function completeExchange() {
    setCompleteBusy(true);
    setRescueError('');
    try { await api.completeGroup(id); await refresh(); setNotice('The exchange is complete.'); }
    catch (completeError) { setRescueError(completeError.message || 'Could not complete the exchange.'); }
    finally { setCompleteBusy(false); }
  }
  return <PageFrame title={group.groupName} subtitle={`A little joy for ${roster.length} people.`}>
    <div className="dashboard-grid">
      <Card className="dashboard-main">
        <div className="group-card-top"><div><span className="eyebrow">Gift exchange</span><h2>Let the good things begin.</h2></div><StatusBadge status={group.status} /></div>
        <Stepper status={group.status} />
        <div className="budget-line"><span>Gift budget</span><b>₹{group.budgetMin} – ₹{group.budgetMax}</b></div>
        {group.exchangeDate && <p className="callout">Exchange date · {group.exchangeDate}</p>}
        {['REVEALING', 'COMPLETED'].includes(group.status) && <GiftReceipt id={id} readOnly={group.status === 'COMPLETED'} />}
        <div className="member-list"><h3>Your circle <span>{roster.length}</span></h3>
          {roster.length ? roster.map(member => <div className="member-row" key={member.memberRef}>
            <span className="avatar">{member.displayName?.slice(0, 1)?.toUpperCase()}</span>
            <b>{member.displayName}{member.isMe ? ' (you)' : ''}</b>
            <span>{member.isOrganizer ? 'Host' : ''}</span>
            <span className="progress-chip">{member.hasWishlist ? 'Wishlist ✓' : 'Wishlist ·'}</span>
            <span className="progress-chip">{member.hasExclusions ? 'Exclusions ✓' : 'Exclusions ·'}</span>
          </div>) : <EmptyState title="No active members yet.">Invite people to join your circle to get the exchange started.</EmptyState>}
        </div>
        <div className="quick-links">
          <Link to={`/groups/${id}/wishlist`}>My wishlist & delivery <ArrowRight size={14} /></Link>
          <Link to={`/groups/${id}/exclusions`}>Exclusions <ArrowRight size={14} /></Link>
          <Link to={`/groups/${id}/warmth`}>Winter wishes <ArrowRight size={14} /></Link>
          <Link to={`/groups/${id}/kindness`}>Kindness <ArrowRight size={14} /></Link>
        </div>
        {roster.find(member => member.isOrganizer)?.organizerContact && <p className="callout">Organizer contact · {roster.find(member => member.isOrganizer).organizerContact}</p>}
        {group.isOrganizer ? <><button className="plain-action" disabled title="The organizer cannot leave this group.">Leave this group</button><small className="muted-copy">The organizer cannot leave while hosting this exchange.</small></> : group.status === 'COMPLETED' ? <><button className="plain-action" disabled>Leave this group</button><small className="muted-copy">This exchange is complete.</small></> : <button className="plain-action" onClick={() => { setWithdrawError(''); setModal('withdraw'); }}>Leave this group</button>}
      </Card>
      <aside className="dashboard-side">
        <Card className="side-card"><span className="step-icon"><Gift size={20} /></span><h3>Your surprise</h3>
          <p>{group.status === 'OPEN' ? 'The host will draw names when everyone is ready.' : 'Your private match is waiting.'}</p>
          {group.status !== 'OPEN' && <Button as={Link} to={`/groups/${id}/reveal`}>Reveal my match <ArrowRight size={15} /></Button>}
        </Card>
        <Card className="side-card"><span className="eyebrow">Draw integrity</span><h3>{report ? 'A fair draw, checked.' : 'No draw yet'}</h3>
          {integrity.busy ? <Spinner label="Checking the draw" /> : integrity.error ? <ErrorState message={integrity.error} onRetry={integrity.refresh} /> : report && <><p>{report.participantCount} participants · {Object.values(integrityChecks).filter(Boolean).length}/{INTEGRITY_ITEMS.length} checks passed{report.drawVersion != null ? ` · draw v${report.drawVersion}` : ''}</p>
            <div className="integrity-list">{INTEGRITY_ITEMS.map(([name,label]) => <span key={name} className={integrityChecks[name] ? 'integrity-pass' : 'integrity-fail'}>{integrityChecks[name] ? '✓' : '×'} {label}</span>)}</div></>}
        </Card>
        {group.isOrganizer && <Card className="side-card organizer-card"><span className="eyebrow">Host corner</span><h3>Keep the circle cosy.</h3>
          <Button onClick={doDraw} disabled={!canDraw || drawBusy}>{drawBusy ? 'Drawing…' : 'Draw names'}</Button>
          {group.status === 'OPEN' && roster.length < 3 && <small className="muted-copy">At least three active members are needed to draw.</small>}
          {drawError && <div className="inline-error" role="alert"><p>{drawError}</p>{group.status === 'OPEN' && roster.length >= 3 && <Button variant="quiet" onClick={doDraw} disabled={drawBusy}>{drawBusy ? 'Retrying…' : 'Retry draw'}</Button>}</div>}
          {import.meta.env.DEV && import.meta.env.VITE_USE_MOCK !== 'false' && <details className="mock-scenarios"><summary>Mock scenario</summary>
            <Button variant="quiet" disabled={group.status !== 'OPEN' || roster.length < 3} onClick={async () => { try { await api.simulateScenario(id, 'DRAW_CONFLICT'); setNotice('Next draw will return DRAW_CONFLICT.'); } catch (scenarioError) { setNotice(scenarioError.message); } }}>Force next draw conflict</Button>
          </details>}
          <button className="plain-action" onClick={openSettings} disabled={group.status !== 'OPEN'}>Edit group settings</button>
          <button className="plain-action" onClick={async () => { try { const result = await api.rotateInvite(id); await navigator.clipboard?.writeText(result.inviteToken); setNotice('A fresh invite token was copied.'); } catch (rotateError) { setNotice(rotateError.message); } }} disabled={group.status !== 'OPEN'}>Rotate invite token</button>
          {group.status === 'REVEALING' && <><div className="rescue-list"><h4>Rescue tasks</h4>
            <small className="muted-copy">If someone withdraws after reveal, arrange a replacement gift for the recipient. Mark the task resolved after the handover.</small>
            {rescue.busy ? <Spinner label="Loading rescue tasks" /> : rescue.error ? <ErrorState message={rescue.error} onRetry={rescue.refresh} /> : rescueTasks.map(task => <div className="rescue-item" key={task.taskId}><span>{task.recipientDisplayName} · {task.status}</span>{task.status === 'OPEN' && <button disabled={taskBusy === task.taskId} onClick={() => resolveTask(task.taskId)}>{taskBusy === task.taskId ? 'Saving…' : 'Resolve'}</button>}</div>)}
            {!rescue.busy && !rescue.error && !rescueTasks.length && <small>No rescue gifts to arrange.</small>}
          </div><p>Once gifts have been handed over and rescue tasks resolved, complete the exchange. This list never shows gift pairings.</p>
            {rescueError && <p className="inline-error" role="alert">{rescueError}</p>}
            <Button variant="quiet" onClick={completeExchange} disabled={completeBusy}>{completeBusy ? 'Completing…' : 'Complete exchange'}</Button>
          </>}
        </Card>}
      </aside>
    </div>
    {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice('')}>Dismiss</button></div>}
    {modal === 'settings' && <Modal title="Group settings" onClose={() => setModal('')}><form className="stack-form" onSubmit={saveSettings}>
      <Input id="editGroupName" label="Group name" required minLength={3} maxLength={60} value={settings?.groupName ?? ''} onChange={event => setSettings({ ...settings, groupName: event.target.value })} />
      <div className="two-fields">
        <Input id="editBudgetMin" label="Minimum budget (₹)" type="number" min="0" max="100000" step="1" required value={settings?.budgetMin ?? ''} onChange={event => setSettings({ ...settings, budgetMin: event.target.value })} />
        <Input id="editBudgetMax" label="Maximum budget (₹)" type="number" min="0" max="100000" step="1" required value={settings?.budgetMax ?? ''} onChange={event => setSettings({ ...settings, budgetMax: event.target.value })} />
      </div>
      <Input id="editExchangeDate" label="Exchange date (optional)" type="date" value={settings?.exchangeDate || ''} onChange={event => setSettings({ ...settings, exchangeDate: event.target.value })} />
      {settingsError && <p className="inline-error" role="alert">{settingsError}</p>}
      <Button type="submit" disabled={settingsBusy}>{settingsBusy ? 'Saving…' : 'Save settings'}</Button>
    </form></Modal>}
    {modal === 'withdraw' && <Modal title="Leave this group?" onClose={() => !withdrawBusy && setModal('')}>
      <p className="callout">{group.status === 'REVEALING' ? 'The draw is frozen. The host will arrange a rescue gift if needed.' : group.status === 'DRAWN' ? 'The draw may need to be regenerated for everyone.' : 'You will be removed from this gift exchange.'}</p>
      {withdrawError && <p className="inline-error" role="alert">{withdrawError}</p>}
      <div className="modal-actions"><Button variant="quiet" disabled={withdrawBusy} onClick={() => setModal('')}>Stay in group</Button>
        <Button disabled={withdrawBusy} onClick={leaveGroup}>{withdrawBusy ? 'Leaving…' : 'Confirm leave'}</Button>
      </div>
    </Modal>}
  </PageFrame>;
}

const DELIVERY_LABELS = { HOST: 'Organizer handover', MEET: 'Meet in person', COURIER: 'Courier delivery' };

function DeliveryPreferences({ id, initial }) {
  const [method, setMethod] = useState(initial?.method || '');
  const [instructions, setInstructions] = useState(initial?.instructions || '');
  const [consent, setConsent] = useState(Boolean(initial));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  async function save(event) {
    event.preventDefault();
    setBusy(true); setMessage(''); setError('');
    try {
      await api.putDelivery(id, method ? { method, instructions: instructions.trim() } : null);
      if (!method) setInstructions('');
      setMessage(method ? 'Delivery preferences saved for your matched sender.' : 'Delivery sharing has been cleared.');
    } catch (err) { setError(err.message || 'Could not save delivery preferences.'); }
    finally { setBusy(false); }
  }
  return <Card className="form-card delivery-preferences"><h2>Gift delivery preferences</h2>
    <p>Choose how you’d like to receive your gift. Nothing is shared until you save.</p>
    <form className="stack-form" onSubmit={save}>
      <label className="field"><span>Handover method</span><select value={method} onChange={event => { setMethod(event.target.value); setConsent(false); setMessage(''); }}>
        <option value="">Do not share a preference</option>
        {Object.entries(DELIVERY_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      {method && <><label className="field"><span>Optional instructions</span><textarea maxLength={240} value={instructions} onChange={event => { setInstructions(event.target.value); setConsent(false); setMessage(''); }} placeholder="For example, meet at the college reception after class" /></label>
        <small className="muted-copy">Only include contact or delivery details you’re comfortable sharing with your matched sender. Avoid a home address if a public handover works.</small>
        <label className="delivery-consent"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} required /> I agree to share these details with my matched sender after reveal.</label></>}
      <Button type="submit" disabled={busy || Boolean(method && !consent)}>{busy ? 'Saving…' : 'Save delivery preferences'}</Button>
      {error && <p className="inline-error" role="alert">{error}</p>}
      {message && <p className="success-copy" role="status">{message}</p>}
    </form>
  </Card>;
}

function OrganizerContact({ id, initial }) {
  const [contact, setContact] = useState(initial || '');
  const [consent, setConsent] = useState(Boolean(initial));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  async function save(event) {
    event.preventDefault(); setBusy(true); setError(''); setMessage('');
    try { await api.putOrganizerContact(id, contact.trim() || null); setMessage(contact.trim() ? 'Organizer contact shared with group members.' : 'Organizer contact removed.'); }
    catch (err) { setError(err.message || 'Could not save organizer contact.'); }
    finally { setBusy(false); }
  }
  return <Card className="form-card delivery-preferences"><h2>Organizer contact</h2>
    <p>Share a contact method so members can arrange gift handovers with you.</p>
    <form className="stack-form" onSubmit={save}>
      <Input id="organizerContact" label="Contact method (optional)" maxLength={160} value={contact} onChange={event => { setContact(event.target.value); setConsent(false); setMessage(''); }} placeholder="Email or phone number" />
      {contact.trim() && <label className="delivery-consent"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} required /> I agree to share this contact with active members of this group.</label>}
      <Button type="submit" disabled={busy || Boolean(contact.trim() && !consent)}>{busy ? 'Saving…' : 'Save organizer contact'}</Button>
      {error && <p className="inline-error" role="alert">{error}</p>}{message && <p className="success-copy" role="status">{message}</p>}
    </form>
  </Card>;
}

export function WishlistPage() {
  const { id } = useParams();
  const me = useAsync(() => api.getMe(id), [id]);
  const group = useAsync(() => api.getGroup(id), [id]);
  const [items, setItems] = useState([]);
  const [draft, setDraft] = useState('');
  const [notice, setNotice] = useState('');
  const [saveBusy, setSaveBusy] = useState(false);
  const [saveError, setSaveError] = useState('');
  useEffect(() => { if (me.data) setItems(me.data.wishlist || []); }, [me.data]);
  const readOnly = group.data?.status === 'COMPLETED';
  async function save() {
    setSaveBusy(true); setSaveError(''); setNotice('');
    try { await api.putWishlist(id, items); setNotice('Your wishlist is saved privately.'); }
    catch (error) { setSaveError(error.message || 'Your wishlist could not be saved. Please try again.'); }
    finally { setSaveBusy(false); }
  }
  if (me.busy || group.busy) return <PageFrame title="A few things I’d love."><Spinner /></PageFrame>;
  if (me.error || group.error) return <PageFrame title="Wishlist unavailable"><ErrorState message={me.error || group.error} onRetry={me.error ? me.refresh : group.refresh} /></PageFrame>;
  return <PageFrame title="A few things I’d love." subtitle="Only your Secret Santa can see your wishlist.">
    <Card className="form-card">
      {readOnly ? <p className="callout">This exchange is complete, so your wishlist is read-only.</p> : <div className="inline-add">
        <Input id="wishItem" label="Gift idea" maxLength={LIMITS.wishlist.itemMax} value={draft} onChange={event => setDraft(event.target.value)} placeholder="A book for slow evenings" />
        <Button disabled={!draft.trim() || items.length >= LIMITS.wishlist.maxItems} onClick={() => { setItems([...items, draft.trim()]); setDraft(''); }}>Add <Plus size={15} /></Button>
      </div>}
      <div className="wish-list">{items.length ? items.map((item, index) => <div className="wish-item" key={`${item}-${index}`}><span>✦</span><span>{item}</span>
        {!readOnly && <button aria-label={`Remove ${item}`} onClick={() => setItems(items.filter((_, itemIndex) => itemIndex !== index))}><Trash2 size={15} /></button>}
      </div>) : <EmptyState title="Your wishlist is empty.">Add a few gift ideas to help your Secret Santa choose something thoughtful.</EmptyState>}</div>
      {!readOnly && <div className="form-actions"><span>{items.length}/{LIMITS.wishlist.maxItems} ideas</span><Button disabled={saveBusy} onClick={save}>{saveBusy ? 'Saving…' : 'Save wishlist'} <Check size={15} /></Button></div>}
      {saveError && <p role="alert" className="inline-error">{saveError}</p>}
      {notice && <p role="status" className="success-copy">{notice}</p>}
    </Card>
    <DeliveryPreferences key={id} id={id} initial={me.data?.deliveryPreferences} />
    {me.data?.isOrganizer && <OrganizerContact key={`host-${id}`} id={id} initial={me.data.organizerContact} />}
  </PageFrame>;
}

export function ExclusionsPage() {
  const { id } = useParams();
  const members = useAsync(() => api.listMembers(id), [id]);
  const me = useAsync(() => api.getMe(id), [id]);
  const group = useAsync(() => api.getGroup(id), [id]);
  const [selected, setSelected] = useState([]);
  const [notice, setNotice] = useState('');
  const [saveBusy, setSaveBusy] = useState(false);
  const [saveError, setSaveError] = useState('');
  useEffect(() => { if (me.data) setSelected(me.data.exclusions || []); }, [me.data]);
  if (members.busy || me.busy || group.busy) return <PageFrame title="A few gentle boundaries"><Spinner /></PageFrame>;
  if (members.error || me.error || group.error) return <PageFrame title="A few gentle boundaries"><ErrorState message={members.error || me.error || group.error} onRetry={members.error ? members.refresh : me.error ? me.refresh : group.refresh} /></PageFrame>;

  const readOnly = group.data.status !== 'OPEN';
  const choices = members.data.members.filter(member => !member.isMe);
  return <PageFrame title="A few gentle boundaries." subtitle="Exclusions are private and directed: they only affect your own match.">
    <Card className="form-card">
      {readOnly && <p className="callout">The draw has started, so exclusions are read-only.</p>}
      <div className="choice-list">{choices.length ? choices.map(member => {
        const checked = selected.includes(member.memberRef);
        const limitReached = !checked && selected.length >= LIMITS.exclusions.maxItems;
        return <label className="choice-row" key={member.memberRef}>
          <input type="checkbox" checked={checked} disabled={readOnly || limitReached} onChange={event => setSelected(event.target.checked ? [...selected, member.memberRef] : selected.filter(ref => ref !== member.memberRef))} />
          <span>{member.displayName}</span>
        </label>;
      }) : <EmptyState title="No other members yet.">Once someone else joins your circle, you can set private exclusions here.</EmptyState>}</div>
      <p className="callout">Choosing someone means you won’t be matched to give them a gift. It does not change their choices.</p>
      {!readOnly && <><div className="form-actions"><span>{selected.length}/{LIMITS.exclusions.maxItems} people</span>
        <Button disabled={saveBusy} onClick={async () => { setSaveBusy(true); setSaveError(''); setNotice(''); try { await api.putExclusions(id, selected); setNotice('Your exclusions are saved.'); } catch (error) { setSaveError(error.message || 'Your exclusions could not be saved. Please try again.'); } finally { setSaveBusy(false); } }}>{saveBusy ? 'Saving…' : 'Save exclusions'}</Button>
      </div>{saveError && <p className="inline-error" role="alert">{saveError}</p>}{notice && <p role="status">{notice}</p>}</>}
    </Card>
  </PageFrame>;
}

function GiftReceipt({ id, readOnly }) {
  const { data, error, busy, refresh, setData } = useAsync(() => api.getMe(id), [id]);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  async function confirm(received) {
    setSaving(true); setSaveError('');
    try { await api.putGiftProgress(id, { received }); setData({ ...data, giftReceived: received }); }
    catch (err) { setSaveError(err.message || 'Could not update your receipt.'); }
    finally { setSaving(false); }
  }
  return <section className="gift-tracking"><h3>My gift receipt</h3>
    {busy ? <Spinner /> : error ? <ErrorState message={error} onRetry={refresh} /> : <>
      <p>{data?.giftReceived ? 'You confirmed your gift was received.' : 'Confirm when you receive your gift. Your sender can see the confirmation after reveal.'}</p>
      {!readOnly && <Button variant="quiet" disabled={saving} onClick={() => confirm(!data?.giftReceived)}>{saving ? 'Saving…' : data?.giftReceived ? 'Undo confirmation' : 'Confirm gift received'}</Button>}
    </>}
    {saveError && <p className="inline-error" role="alert">{saveError}</p>}
  </section>;
}

function GiftProgress({ id, recipientConfirmed, onRefresh }) {
  const { data, error, busy, refresh, setData } = useAsync(async () => ({ me: await api.getMe(id), group: await api.getGroup(id) }), [id]);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const current = data?.me?.giftProgress || 'PLANNING';
  async function update(status) {
    setSaving(true); setSaveError('');
    try { await api.putGiftProgress(id, { status }); setData({ ...data, me: { ...data.me, giftProgress: status } }); }
    catch (err) { setSaveError(err.message || 'Could not update gift progress.'); }
    finally { setSaving(false); }
  }
  return <section className="gift-tracking"><h3>My gift progress</h3>
    {busy ? <Spinner /> : error ? <ErrorState message={error} onRetry={refresh} /> : <>
      <p>Current step · {current === 'PLANNING' ? 'Planning' : current === 'PURCHASED' ? 'Purchased' : 'Delivered'}</p>
      {data?.group?.status === 'REVEALING' && <div className="inline-actions">
        {[['PLANNING', 'Planning'], ['PURCHASED', 'Mark purchased'], ['DELIVERED', 'Mark delivered']].map(([status, label]) =>
          <Button key={status} variant="quiet" disabled={saving || current === status} onClick={() => update(status)}>{label}</Button>)}
      </div>}
      <p>{recipientConfirmed ? 'Your recipient confirmed receipt.' : 'Your recipient has not confirmed receipt yet.'}</p>
      <Button variant="quiet" disabled={saving} onClick={async () => { setSaveError(''); try { await onRefresh(); } catch (err) { setSaveError(err.message || 'Could not refresh receipt.'); } }}>Refresh receipt status</Button>
    </>}
    {saveError && <p className="inline-error" role="alert">{saveError}</p>}
  </section>;
}

function HostHandover({ id, handover }) {
  const members = useAsync(() => api.listMembers(id), [id]);
  const host = members.data?.members?.find(member => member.isOrganizer);
  return <><p>{host ? `Organizer: ${host.displayName}. ` : ''}{handover ? 'Arrange a private handover with your organizer.' : 'The organizer can help coordinate delivery.'}</p>
    {host?.organizerContact ? <p className="delivery-instructions">Organizer contact · {host.organizerContact}</p> : <p>The organizer can share a contact method in My wishlist & delivery.</p>}
  </>;
}

function RevealDelivery({ id, preferences }) {
  const method = preferences?.method;
  return <section className="reveal-delivery" aria-labelledby="delivery-title"><h3 id="delivery-title">Gift delivery</h3>
    {method && <p><strong>{DELIVERY_LABELS[method] || 'Delivery preference'}</strong></p>}
    <HostHandover id={id} handover={method === 'HOST' || !method} />
    {preferences?.instructions && <p className="delivery-instructions">{preferences.instructions}</p>}
    {!method && <p>Your recipient hasn’t shared delivery instructions yet.</p>}
  </section>;
}

export function RevealPage() {
  const { id } = useParams();
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [boxOpened, setBoxOpened] = useState(false);
  const [error, setError] = useState('');

  async function open() {
    setBoxOpened(true);
    setBusy(true);
    setError('');
    try {
      const value = await api.reveal(id);
      setResult(value);
      if (!value.recipientWithdrawn && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) confetti({ particleCount: 100, spread: 70, origin: { y: .65 }, colors: ['#5b1a2b', '#c9a24b', '#b3262e', '#fbf4e6'] });
    } catch (revealError) {
      setBoxOpened(false);
      setError(revealError.message);
    } finally {
      setBusy(false);
    }
  }

  return <PageFrame title={result ? 'A little surprise, just for you.' : 'Your gift is waiting.'} subtitle={result ? 'Keep this secret close.' : 'When you’re ready, tap the gift to reveal your match.'}>
    <Card className="reveal-card">
      {!result ? <><GiftBox onOpen={open} opened={boxOpened} />{busy && <Spinner label="Unwrapping your surprise" />}</>
        : result.recipientWithdrawn ? <div className="recipient-card"><Heart size={34} /><h2>Plans changed, kindness stays.</h2><p>Your match stepped away. Check with the host before buying a gift. The host can review any rescue tasks in the group dashboard.</p></div>
          : <div className="recipient-card"><div className="recipient-label">You’re gifting to</div><h2>{result.recipient.displayName}</h2>
            <p className="recipient-budget">Gift budget · ₹{result.budgetMin} – ₹{result.budgetMax}</p>
            {result.exchangeDate && <p className="recipient-budget">Exchange date · {result.exchangeDate}</p>}
            <div className="recipient-wishlist"><h3>A few things they’d love</h3>
              {result.recipient.wishlist?.length ? <ul>{result.recipient.wishlist.map((item, index) => <li key={index}>{item}</li>)}</ul> : <p>No wishlist shared. A thoughtful surprise is perfect.</p>}
              {result.recipient.winterWishText && <p className="callout">Their winter wish: “{result.recipient.winterWishText}”</p>}
            </div>
            <RevealDelivery id={id} preferences={result.recipient.deliveryPreferences} />
            <GiftProgress id={id} recipientConfirmed={Boolean(result.recipient.giftReceived)} onRefresh={async () => setResult(await api.reveal(id))} />
            <section className="gift-next-steps" aria-labelledby="gift-next-steps-title">
              <h3 id="gift-next-steps-title">What happens next</h3>
              <ol>
                <li><strong>Check the wishlist and budget.</strong> Use the ideas above to choose a thoughtful gift.</li>
                <li><strong>Buy the gift.</strong> Purchase it yourself from a shop or online within the group budget.</li>
                <li><strong>Arrange the handover.</strong> Coordinate privately or ask the host to collect the gift. Avoid posting personal addresses in the group.</li>
                <li><strong>Give the gift.</strong> Hand it over on exchange day.</li>
                <li><strong>Complete the exchange.</strong> The host can mark the group complete from its dashboard after handover.</li>
              </ol>
            </section>
          </div>}
      {error && <p className="inline-error" role="alert">{error}</p>}
      {result && <Button as={Link} to={`/groups/${id}`}>Back to your group <ArrowRight size={15} /></Button>}
    </Card>
    <p className="privacy-caption">Your match is private. Only you see this reveal.</p>
  </PageFrame>;
}
export function WarmthPage() {
  const { id } = useParams();
  const me = useAsync(() => api.getMe(id), [id]);
  const others = useAsync(() => api.getWishes(id), [id]);
  const [text, setText] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [saveBusy, setSaveBusy] = useState(false);
  const [busyWish, setBusyWish] = useState('');
  useEffect(() => { if (me.data) setText(me.data.winterWish?.text || ''); }, [me.data]);
  const ownWish = me.data?.winterWish;
  const wishLocked = ownWish?.status === 'PLEDGED';
  const savedText = ownWish?.text || '';

  async function saveWish(value) {
    setSaveBusy(true); setError(''); setNotice('');
    try {
      await api.putWish(id, { text: value.trim() || null });
      await me.refresh();
      setNotice(value.trim() ? 'Your winter wish is saved.' : 'Your winter wish has been cleared.');
    } catch (saveError) {
      setError(saveError.code === 'WISH_ALREADY_PLEDGED' ? 'Your wish has already been pledged and can no longer be edited or cleared.' : wishErrorMessage(saveError));
      if (saveError.code === 'WISH_ALREADY_PLEDGED') await me.refresh();
    } finally { setSaveBusy(false); }
  }

  async function togglePledge(wish) {
    setBusyWish(wish.memberRef); setError(''); setNotice('');
    try {
      await api.pledgeWish(id, wish.memberRef, !wish.pledgedByMe);
      await others.refresh();
      setNotice(wish.pledgedByMe ? 'Your pledge was removed.' : 'Thank you for offering to help. The pledge is anonymous.');
    } catch (pledgeError) {
      setError(wishErrorMessage(pledgeError));
      await others.refresh();
    } finally { setBusyWish(''); }
  }

  if (me.busy || others.busy) return <PageFrame title="A little winter warmth."><Spinner /></PageFrame>;
  if (me.error || others.error) return <PageFrame title="Winter wishes unavailable"><ErrorState message={me.error || others.error} onRetry={() => { me.refresh(); others.refresh(); }} /></PageFrame>;
  const wishes = others.data?.wishes || [];
  return <PageFrame title="A little winter warmth." subtitle="Small wishes, quietly made possible.">
    <Card className="form-card">
      <span className="eyebrow">My winter wish</span>
      {wishLocked && <p className="callout">Someone has pledged to help with this wish. It is locked while the pledge is active.</p>}
      <label className="sr-only" htmlFor="winterWish">Write a small winter wish</label>
      <textarea id="winterWish" className="wish-textarea" maxLength={LIMITS.winterWish.max} value={text} disabled={wishLocked || saveBusy} onChange={event => setText(event.target.value)} placeholder="Something small that would make winter brighter…" />
      <div className="form-actions"><span>{text.length}/{LIMITS.winterWish.max} characters</span>
        <div className="inline-actions"><Button disabled={wishLocked || saveBusy || text.trim() === savedText} onClick={() => saveWish(text)}>{saveBusy ? 'Saving…' : 'Save wish'}</Button>
          {savedText && !wishLocked && <Button variant="quiet" disabled={saveBusy} onClick={() => { setText(''); saveWish(''); }}>Clear wish</Button>}</div>
      </div>
      <p className="privacy-caption">Your wish is shared with your group without showing who pledged.</p>
    </Card>
    <div className="section-heading warmth-heading"><span className="eyebrow">Pass a little warmth on</span><h2>Small wishes from your circle.</h2><p>Pledges are anonymous. The wisher never sees who made one.</p></div>
    {wishes.length ? <div className="group-grid">{wishes.map(wish => <Card className="wish-card" key={wish.memberRef}>
      <span className="avatar" aria-hidden="true">{wish.displayName?.slice(0, 1)?.toUpperCase()}</span>
      <span className="eyebrow">A wish from {wish.displayName}</span><p>“{wish.text}”</p>
      {wish.pledgedByMe && <p className="success-copy" role="status">You pledged to help. Your name stays private.</p>}
      <Button variant="quiet" disabled={busyWish === wish.memberRef || (wish.status === 'PLEDGED' && !wish.pledgedByMe)} onClick={() => togglePledge(wish)}>
        {busyWish === wish.memberRef ? 'Saving…' : wish.pledgedByMe ? 'Remove my pledge' : wish.status === 'PLEDGED' ? 'Already pledged' : 'I can help'}
      </Button>
    </Card>)}</div> : <EmptyState title="No wishes to share just yet.">Check back later to see if someone in your circle could use a little help.</EmptyState>}
    {error && <p className="inline-error warmth-feedback" role="alert">{error}</p>}
    {notice && <p className="success-copy warmth-feedback" role="status">{notice}</p>}
  </PageFrame>;
}

export function KindnessPage() {
  const { id } = useParams();
  const { data, error, busy, refresh } = useAsync(() => api.getKindness(id), [id]);
  const [busyChallenge, setBusyChallenge] = useState('');
  const [actionError, setActionError] = useState('');
  const [notice, setNotice] = useState('');
  const completed = data?.completedChallengeIds || [];

  async function markComplete(challengeId) {
    setBusyChallenge(challengeId); setActionError(''); setNotice('');
    try {
      await api.completeChallenge(id, challengeId);
      await refresh();
      setNotice('Kind act added to your private progress.');
    } catch (completeError) {
      setActionError(completeError.message || 'Could not save your progress. Please try again.');
    } finally { setBusyChallenge(''); }
  }

  return <PageFrame title="Kindness looks good on you." subtitle="Small acts make the season warmer. This progress is just for you.">
    {busy ? <Spinner /> : error ? <ErrorState message={error} onRetry={refresh} /> : <>
      <p className="kindness-progress" role="status">{completed.length} of {KINDNESS_CHALLENGES.length} kind acts completed · only you can see this progress</p>
      {actionError && <p className="inline-error" role="alert">{actionError}</p>}
      {notice && <p className="success-copy" role="status">{notice}</p>}
      <div className="kindness-grid">{KINDNESS_CHALLENGES.map((task, index) => {
        const done = completed.includes(task.id);
        return <Card className={`kindness-card ${done ? 'is-done' : ''}`} key={task.id}>
          <span className="step-number">{String(index + 1).padStart(2, '0')}</span><span className="step-icon"><Heart size={18} /></span>
          <h3>{task.title}</h3>
          <Button variant={done ? 'quiet' : 'primary'} disabled={done || busyChallenge === task.id} onClick={() => markComplete(task.id)}>
            {busyChallenge === task.id ? 'Saving…' : done ? <><Check size={15} /> Done</> : 'Mark as done'}
          </Button>
        </Card>;
      })}</div>
    </>}
  </PageFrame>;
}
