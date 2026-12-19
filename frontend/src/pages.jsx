import { useEffect, useState } from 'react';
import { Link, Navigate, Outlet, useLocation, useNavigate, useOutletContext, useParams, useSearchParams } from 'react-router-dom';
import confetti from 'canvas-confetti';
import { ArrowLeft, ArrowRight, Check, Copy, Gift, Heart, LogOut, Plus, Snowflake, Trash2 } from 'lucide-react';
import * as auth from './services/auth.js';
import * as api from './services/api.js';
import { KINDNESS_CHALLENGES } from './constants/kindness.js';
import { LIMITS } from './constants/limits.js';
import { Button, Card, EmptyState, ErrorState, GiftBox, Input, Modal, SnowFall, Spinner, StatusBadge, Stepper } from './components/index.jsx';

export function Shell() {
  const [user, setUser] = useState(undefined); const location = useLocation(); const navigate = useNavigate();
  useEffect(() => { auth.currentUser().then(setUser); }, []);
  const mock = import.meta.env.VITE_USE_MOCK !== 'false';
  if (!mock && user === undefined) return <div className="app-loading"><Spinner label="Warming things up" /></div>;
  const signOut = async () => { await auth.logout(); setUser(null); navigate('/'); };
  return <div className="app-shell"><SnowFall /><header className="app-header"><Link className="brand" to="/"><span className="brand-mark"><Gift size={18} /></span>WarmWish</Link><nav><Link to="/groups">My groups</Link>{user ? <button className="nav-user" onClick={signOut}><LogOut size={15}/> Sign out</button> : <Link className="nav-user" to={`/auth?returnTo=${encodeURIComponent(location.pathname + location.search)}`}>Sign in</Link>}</nav></header><Outlet context={{ user, setUser }} /></div>;
}

export function Protected() { const location = useLocation(); const [user, setUser] = useState(undefined); useEffect(() => { auth.currentUser().then(setUser); }, []); if (user === undefined) return <div className="app-loading"><Spinner /></div>; return user ? <Outlet /> : <Navigate to={`/auth?returnTo=${encodeURIComponent(location.pathname + location.search)}`} replace />; }

export function Landing() { return <main className="page-shell"><SnowFall/><header className="site-header"><Link className="brand" to="/"><span className="brand-mark"><Gift size={19}/></span>WarmWish</Link><span className="header-note"><Snowflake size={15}/> A little warmth goes a long way</span><Button as={Link} to="/auth" variant="quiet">Sign in</Button></header><section className="hero"><div className="hero-copy"><div className="eyebrow"><span/> A kinder kind of Secret Santa</div><h1>Make someone’s<br/><em>winter warmer.</em></h1><p className="hero-lede">Bring your people a little closer with thoughtful gifts, private wishes, and small acts of kindness.</p><div className="hero-actions"><Button as={Link} to="/groups/new">Start a group <ArrowRight size={17}/></Button><a className="text-link" href="#how-it-works">Explore WarmWish</a></div><div className="trust-note"><Heart size={16}/> Your gift match stays yours alone.</div></div><div className="hero-art" aria-label="A wrapped winter gift" role="img"><div className="halo"/><div className="sparkle sparkle-one">✦</div><div className="sparkle sparkle-two">✧</div><div className="gift-card"><div className="gift-bow"><i/><i/></div><div className="gift-lid"/><div className="gift-box"><span className="gift-ribbon"/><span className="gift-ribbon vertical"/><span className="gift-stamp">for you<br/><b>with care</b></span></div><div className="gift-shadow"/></div><div className="floating-note"><Heart size={15} fill="currentColor"/> A thoughtful surprise</div><span className="art-caption">A little joy, wrapped just for you</span></div></section><section className="how-section" id="how-it-works"><div className="section-heading"><span className="eyebrow">The lovely little plan</span><h2>Good things happen when we <em>show up.</em></h2><p>Gather, share a few wishes, and make someone's winter warmer.</p></div><div className="steps-grid">{[['01','Gather your people','Create a group, set a comfy budget, and invite your friends with one link.'],['02','Share a few wishes','Add gift ideas and gentle exclusions so every surprise feels just right.'],['03','Make winter warmer','Reveal your match privately, then pass a little kindness along.']].map(([n,title,desc])=><Card className="step-card" key={n}><span className="step-number">{n}</span><span className="step-icon"><Gift size={21}/></span><h3>{title}</h3><p>{desc}</p></Card>)}</div></section></main>; }

export function AuthPage() {
  const [mode, setMode] = useState('login'); const [form, setForm] = useState({ name: '', email: '', password: '', code: '' }); const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [params] = useSearchParams(); const nav = useNavigate(); const { setUser } = useOutletContext();
  const change = e => setForm({ ...form, [e.target.name]: e.target.value });
  async function submit(e) { e.preventDefault(); setError(''); setBusy(true); try { if (mode === 'register') { await auth.register(form); setMode('verify'); } else if (mode === 'verify') { await auth.verifyRegistration(form.email, form.code); setMode('login'); } else { const result = await auth.login(form); if (!result.isSignedIn) { const step = result.nextStep?.signInStep; setError(step ? `Sign-in needs another step (${step.replaceAll('_', ' ').toLowerCase()}). Please complete that verification.` : 'Sign-in did not complete. Please check your details and try again.'); return; } if (!result.user) throw new Error('Sign-in succeeded, but your account session is not ready. Please try again.'); setUser?.(result.user); nav(params.get('returnTo') || '/groups', { replace: true }); } } catch (err) { setError(err.message || 'Please try again.'); } finally { setBusy(false); } }
  return <main className="auth-layout"><Card className="auth-card"><Link className="back-link" to="/"><ArrowLeft size={15}/> Back home</Link><div className="eyebrow"><span/> {mode === 'verify' ? 'One quick check' : 'A little winter magic'}</div><h1>{mode === 'verify' ? 'Check your email.' : mode === 'register' ? 'Join the circle.' : 'Welcome back.'}</h1><p>{mode === 'verify' ? 'Enter the confirmation code we sent you.' : 'Sign in to find your people and start something warm.'}</p><form onSubmit={submit} className="stack-form">{mode === 'register' && <Input id="name" label="Your name" name="name" autoComplete="name" required maxLength={LIMITS.displayName.max} value={form.name} onChange={change}/>}<Input id="email" label="Email address" name="email" type="email" autoComplete="email" required value={form.email} onChange={change}/>{mode === 'verify' ? <Input id="code" label="Confirmation code" name="code" inputMode="numeric" required value={form.code} onChange={change}/> : <Input id="password" label="Password" name="password" type="password" autoComplete={mode === 'register' ? 'new-password' : 'current-password'} minLength={8} required value={form.password} onChange={change}/>}<Button type="submit" disabled={busy}>{busy ? 'One moment…' : mode === 'verify' ? 'Verify email' : mode === 'register' ? 'Create account' : 'Sign in'} <ArrowRight size={16}/></Button></form>{error && <p className="inline-error" role="alert">{error}</p>}{mode !== 'verify' && <p className="auth-switch">{mode === 'login' ? 'New to WarmWish?' : 'Already have an account?'} <button onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError(''); }}>{mode === 'login' ? 'Create an account' : 'Sign in'}</button></p>}</Card><aside className="auth-aside"><Snowflake/><h2>There’s room<br/>for a little more <em>warmth.</em></h2><p>Private gift matches. Thoughtful wishes. A reason to reach out.</p><span>Made for the moments that bring us closer.</span></aside></main>;
}

function PageFrame({ title, subtitle, children }) { return <main className="content-wrap"><div className="page-heading"><span className="eyebrow"><span/> Your winter circle</span><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>{children}</main>; }
function useAsync(load, deps) { const [data,setData]=useState(null); const [error,setError]=useState(''); const [busy,setBusy]=useState(true); const refresh=async()=>{setBusy(true);setError('');try{setData(await load());}catch(e){setError(e.message);}finally{setBusy(false);}}; useEffect(()=>{refresh(); // eslint-disable-next-line react-hooks/exhaustive-deps -- this hook intentionally accepts the caller's dependency list.
},deps); return {data,error,busy,refresh,setData}; }

export function GroupsPage() { const {data,error,busy,refresh}=useAsync(()=>api.listGroups(),[]); return <PageFrame title="Your groups" subtitle="Your winter celebrations, all in one place."><div className="toolbar"><span>{data?.groups?.length ?? 0} circles</span><div><Button as={Link} to="/join" variant="quiet">Join with invite</Button><Button as={Link} to="/groups/new"><Plus size={16}/> Create group</Button></div></div>{busy?<Spinner/>:error?<ErrorState message={error} onRetry={refresh}/>:!data?.groups?.length?<EmptyState title="Your first winter circle starts here.">Create a group and invite your favourite people to join.</EmptyState>:<div className="group-grid">{data.groups.map(group=><Link to={`/groups/${group.groupId}`} className="group-card card" key={group.groupId}><div className="group-card-top"><span className="mini-gift"><Gift/></span><StatusBadge status={group.status}/></div><h2>{group.groupName}</h2><p>{group.isOrganizer?'You’re hosting this exchange':'You’re part of this exchange'}</p><span className="card-arrow">Open circle <ArrowRight size={15}/></span></Link>)}</div>}</PageFrame>; }

export function CreateGroupPage() { const nav=useNavigate(); const [form,setForm]=useState({groupName:'',budgetMin:'300',budgetMax:'700',displayName:''}); const [result,setResult]=useState(null); const [error,setError]=useState(''); const [busy,setBusy]=useState(false); const change=e=>setForm({...form,[e.target.name]:e.target.value}); async function submit(e){e.preventDefault();setBusy(true);setError('');try{setResult(await api.createGroup({...form,budgetMin:Number(form.budgetMin),budgetMax:Number(form.budgetMax)}));}catch(err){setError(err.message);}finally{setBusy(false);}} const copy=async value=>navigator.clipboard?.writeText(value); if(result)return <PageFrame title="Your circle is ready." subtitle="Save this invite now. It is shown only once."><Card className="form-card invite-card"><span className="mini-gift"><Gift/></span><h2>{result.group.groupName}</h2><label className="field"><span>Invite token</span><div className="copy-field"><input readOnly value={result.inviteToken}/><button onClick={()=>copy(result.inviteToken)} aria-label="Copy invite token"><Copy size={17}/></button></div></label><p className="callout">Keep this somewhere safe. You won't see it again, but you can rotate it later.</p><Button onClick={()=>nav(`/groups/${result.group.groupId}`)}>Open your group <ArrowRight size={16}/></Button></Card></PageFrame>; return <PageFrame title="Start a winter circle." subtitle="A thoughtful exchange starts with a few simple details."><Card className="form-card"><form onSubmit={submit} className="stack-form"><Input id="groupName" label="Group name" name="groupName" required minLength={3} maxLength={60} placeholder="The cosy crew" value={form.groupName} onChange={change}/><Input id="displayName" label="Your name in the group" name="displayName" required maxLength={40} value={form.displayName} onChange={change}/><div className="two-fields"><Input id="budgetMin" label="Minimum budget (₹)" name="budgetMin" type="number" min="0" max="100000" required value={form.budgetMin} onChange={change}/><Input id="budgetMax" label="Maximum budget (₹)" name="budgetMax" type="number" min="0" max="100000" required value={form.budgetMax} onChange={change}/></div>{error&&<p className="inline-error" role="alert">{error}</p>}<Button type="submit" disabled={busy}>{busy?'Creating…':'Create group'} <ArrowRight size={16}/></Button></form></Card></PageFrame>; }

export function JoinPage() { const [params]=useSearchParams(); const [token,setToken]=useState(params.get('token')||''); const [displayName,setName]=useState(''); const [error,setError]=useState(''); const [busy,setBusy]=useState(false); const nav=useNavigate(); async function submit(e){e.preventDefault();setBusy(true);setError('');try{const result=await api.joinGroup(token,displayName);nav(`/groups/${result.group.groupId}`);}catch(e){const map={INVALID_INVITE:'That invite link is invalid or expired.',GROUP_NOT_OPEN:'This group is no longer accepting members.',ALREADY_MEMBER:'You already joined this group.',GROUP_FULL:'This group is full.'};setError(map[e.code]||e.message);}finally{setBusy(false);}} return <PageFrame title="You’re invited." subtitle="Add your name and step into the circle."><Card className="form-card"><form onSubmit={submit} className="stack-form"><Input id="inviteToken" label="Invite token" required value={token} onChange={e=>setToken(e.target.value)} placeholder="groupId.inviteCode"/><Input id="joinName" label="Your name in the group" required maxLength={40} value={displayName} onChange={e=>setName(e.target.value)}/>{error&&<p className="inline-error" role="alert">{error}</p>}<Button type="submit" disabled={busy}>{busy?'Joining…':'Join the group'} <ArrowRight size={16}/></Button></form></Card></PageFrame>; }

export function DashboardPage() {
  const { id } = useParams();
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

  function openSettings() {
    setSettings({ groupName: group.groupName, budgetMin: String(group.budgetMin), budgetMax: String(group.budgetMax) });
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
      await api.updateSettings(id, { groupName: settings.groupName.trim(), budgetMin, budgetMax });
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
    try {
      await api.draw(id);
      await refresh();
      await integrity.refresh();
      setNotice('The names are drawn. Your circle is ready to reveal.');
    } catch (drawError) {
      setNotice(drawError.message);
    }
  }

  if (busy) return <PageFrame title="Opening your circle"><Spinner /></PageFrame>;
  if (error) return <PageFrame title="Circle unavailable"><ErrorState message={error} onRetry={refresh} /></PageFrame>;
  if (members.busy) return <PageFrame title="Opening your circle"><Spinner label="Gathering your circle" /></PageFrame>;
  if (members.error) return <PageFrame title="Members unavailable"><ErrorState message={members.error} onRetry={members.refresh} /></PageFrame>;

  const roster = members.data?.members || [];
  const report = integrity.data?.integrityReport;
  return <PageFrame title={group.groupName} subtitle={`A little joy for ${roster.length} people.`}>
    <div className="dashboard-grid">
      <Card className="dashboard-main">
        <div className="group-card-top"><div><span className="eyebrow">Gift exchange</span><h2>Let the good things begin.</h2></div><StatusBadge status={group.status} /></div>
        <Stepper status={group.status} />
        <div className="budget-line"><span>Gift budget</span><b>₹{group.budgetMin} – ₹{group.budgetMax}</b></div>
        <div className="member-list"><h3>Your circle <span>{roster.length}</span></h3>
          {roster.map(member => <div className="member-row" key={member.memberRef}>
            <span className="avatar">{member.displayName?.slice(0, 1)?.toUpperCase()}</span>
            <b>{member.displayName}{member.isMe ? ' (you)' : ''}</b>
            <span>{member.isOrganizer ? 'Host' : ''}</span>
            <span className="progress-chip">{member.hasWishlist ? 'Wishlist ✓' : 'Wishlist ·'}</span>
            <span className="progress-chip">{member.hasExclusions ? 'Exclusions ✓' : 'Exclusions ·'}</span>
          </div>)}
        </div>
        <div className="quick-links">
          <Link to={`/groups/${id}/wishlist`}>My wishlist <ArrowRight size={14} /></Link>
          <Link to={`/groups/${id}/exclusions`}>Exclusions <ArrowRight size={14} /></Link>
          <Link to={`/groups/${id}/warmth`}>Winter wishes <ArrowRight size={14} /></Link>
          <Link to={`/groups/${id}/kindness`}>Kindness <ArrowRight size={14} /></Link>
        </div>
        <button className="plain-action" onClick={() => setModal('withdraw')}>Leave this group</button>
      </Card>
      <aside className="dashboard-side">
        <Card className="side-card"><span className="step-icon"><Gift size={20} /></span><h3>Your surprise</h3>
          <p>{group.status === 'OPEN' ? 'The host will draw names when everyone is ready.' : 'Your private match is waiting.'}</p>
          {group.status !== 'OPEN' && <Button as={Link} to={`/groups/${id}/reveal`}>Reveal my match <ArrowRight size={15} /></Button>}
        </Card>
        <Card className="side-card"><span className="eyebrow">Draw integrity</span><h3>{report ? 'A fair draw, checked.' : 'No draw yet'}</h3>
          {report && <><p>{report.participantCount} participants · {Object.values(report.checks || {}).filter(Boolean).length} checks passed</p>
            <div className="integrity-list">{Object.entries(report.checks || {}).map(([name, passed]) => <span key={name}>{passed ? '✓' : '×'} {name.replace(/[A-Z]/g, ' $&')}</span>)}</div></>}
        </Card>
        {group.isOrganizer && <Card className="side-card organizer-card"><span className="eyebrow">Host corner</span><h3>Keep the circle cosy.</h3>
          <Button onClick={doDraw} disabled={group.status !== 'OPEN' || roster.length < 3}>Draw names</Button>
          {import.meta.env.VITE_USE_MOCK !== 'false' && <details className="mock-scenarios"><summary>Mock scenario</summary>
            <Button variant="quiet" disabled={group.status !== 'OPEN' || roster.length < 3} onClick={async () => { try { await api.simulateScenario(id, 'DRAW_CONFLICT'); setNotice('Next draw will return DRAW_CONFLICT.'); } catch (scenarioError) { setNotice(scenarioError.message); } }}>Force next draw conflict</Button>
          </details>}
          <button className="plain-action" onClick={openSettings} disabled={group.status !== 'OPEN'}>Edit group settings</button>
          <button className="plain-action" onClick={async () => { try { const result = await api.rotateInvite(id); await navigator.clipboard?.writeText(result.inviteToken); setNotice('A fresh invite token was copied.'); } catch (rotateError) { setNotice(rotateError.message); } }} disabled={group.status !== 'OPEN'}>Rotate invite token</button>
          {group.status === 'REVEALING' && <><div className="rescue-list"><h4>Rescue tasks</h4>
            {(rescue.data?.tasks || []).map(task => <div className="rescue-item" key={task.taskId}><span>{task.recipientDisplayName} · {task.status}</span>{task.status === 'OPEN' && <button onClick={async () => { try { await api.resolveRescueTask(id, task.taskId); await rescue.refresh(); } catch (taskError) { setNotice(taskError.message); } }}>Resolve</button>}</div>)}
            {!rescue.data?.tasks?.length && <small>No rescue gifts to arrange.</small>}
          </div><p>Arrange any rescue gift offline; this list never shows gift pairings.</p>
            <Button variant="quiet" onClick={async () => { try { await api.completeGroup(id); await refresh(); } catch (completeError) { setNotice(completeError.message); } }}>Complete exchange</Button>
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
      {settingsError && <p className="inline-error" role="alert">{settingsError}</p>}
      <Button type="submit" disabled={settingsBusy}>{settingsBusy ? 'Saving…' : 'Save settings'}</Button>
    </form></Modal>}
    {modal === 'withdraw' && <Modal title="Leave this group?" onClose={() => setModal('')}>
      <p className="callout">{group.status === 'REVEALING' ? 'The draw is frozen. The host will arrange a rescue gift if needed.' : group.status === 'DRAWN' ? 'The draw may need to be regenerated for everyone.' : 'You will be removed from this gift exchange.'}</p>
      <div className="modal-actions"><Button variant="quiet" onClick={() => setModal('')}>Stay in group</Button>
        <Button onClick={async () => { try { const result = await api.withdraw(id); setModal(''); setNotice(result.outcome.replaceAll('_', ' ').toLowerCase()); } catch (withdrawError) { setNotice(withdrawError.message); setModal(''); } }}>Confirm leave</Button>
      </div>
    </Modal>}
  </PageFrame>;
}

export function WishlistPage() {
  const { id } = useParams();
  const me = useAsync(() => api.getMe(id), [id]);
  const group = useAsync(() => api.getGroup(id), [id]);
  const [items, setItems] = useState([]);
  const [draft, setDraft] = useState('');
  const [notice, setNotice] = useState('');
  useEffect(() => { if (me.data) setItems(me.data.wishlist || []); }, [me.data]);
  const readOnly = group.data?.status === 'COMPLETED';
  async function save() {
    try { await api.putWishlist(id, items); setNotice('Your wishlist is saved privately.'); }
    catch (saveError) { setNotice(saveError.message); }
  }
  if (me.busy || group.busy) return <PageFrame title="A few things I’d love."><Spinner /></PageFrame>;
  if (me.error || group.error) return <PageFrame title="Wishlist unavailable"><ErrorState message={me.error || group.error} onRetry={me.error ? me.refresh : group.refresh} /></PageFrame>;
  return <PageFrame title="A few things I’d love." subtitle="Only your Secret Santa can see your wishlist.">
    <Card className="form-card">
      {readOnly ? <p className="callout">This exchange is complete, so your wishlist is read-only.</p> : <div className="inline-add">
        <Input id="wishItem" label="Gift idea" maxLength={LIMITS.wishlist.itemMax} value={draft} onChange={event => setDraft(event.target.value)} placeholder="A book for slow evenings" />
        <Button disabled={!draft.trim() || items.length >= LIMITS.wishlist.maxItems} onClick={() => { setItems([...items, draft.trim()]); setDraft(''); }}>Add <Plus size={15} /></Button>
      </div>}
      <div className="wish-list">{items.map((item, index) => <div className="wish-item" key={`${item}-${index}`}><span>✦</span><span>{item}</span>
        {!readOnly && <button aria-label={`Remove ${item}`} onClick={() => setItems(items.filter((_, itemIndex) => itemIndex !== index))}><Trash2 size={15} /></button>}
      </div>)}</div>
      {!readOnly && <div className="form-actions"><span>{items.length}/{LIMITS.wishlist.maxItems} ideas</span><Button onClick={save}>Save wishlist <Check size={15} /></Button></div>}
      {notice && <p role="status" className="success-copy">{notice}</p>}
    </Card>
  </PageFrame>;
}

export function ExclusionsPage() {
  const { id } = useParams();
  const members = useAsync(() => api.listMembers(id), [id]);
  const me = useAsync(() => api.getMe(id), [id]);
  const group = useAsync(() => api.getGroup(id), [id]);
  const [selected, setSelected] = useState([]);
  const [notice, setNotice] = useState('');
  useEffect(() => { if (me.data) setSelected(me.data.exclusions || []); }, [me.data]);
  if (members.busy || me.busy || group.busy) return <PageFrame title="A few gentle boundaries"><Spinner /></PageFrame>;
  if (members.error || me.error || group.error) return <PageFrame title="A few gentle boundaries"><ErrorState message={members.error || me.error || group.error} onRetry={members.error ? members.refresh : me.error ? me.refresh : group.refresh} /></PageFrame>;

  const readOnly = group.data.status !== 'OPEN';
  const choices = members.data.members.filter(member => !member.isMe);
  return <PageFrame title="A few gentle boundaries." subtitle="Exclusions are private and directed: they only affect your own match.">
    <Card className="form-card">
      {readOnly && <p className="callout">The draw has started, so exclusions are read-only.</p>}
      <div className="choice-list">{choices.map(member => {
        const checked = selected.includes(member.memberRef);
        const limitReached = !checked && selected.length >= LIMITS.exclusions.maxItems;
        return <label className="choice-row" key={member.memberRef}>
          <input type="checkbox" checked={checked} disabled={readOnly || limitReached} onChange={event => setSelected(event.target.checked ? [...selected, member.memberRef] : selected.filter(ref => ref !== member.memberRef))} />
          <span>{member.displayName}</span>
        </label>;
      })}</div>
      <p className="callout">Choosing someone means you won’t be matched to give them a gift. It does not change their choices.</p>
      {!readOnly && <><div className="form-actions"><span>{selected.length}/{LIMITS.exclusions.maxItems} people</span>
        <Button onClick={async () => { try { await api.putExclusions(id, selected); setNotice('Your exclusions are saved.'); } catch (saveError) { setNotice(saveError.message); } }}>Save exclusions</Button>
      </div>{notice && <p role="status">{notice}</p>}</>}
    </Card>
  </PageFrame>;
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
      if (!value.recipientWithdrawn) confetti({ particleCount: 100, spread: 70, origin: { y: .65 }, colors: ['#5b1a2b', '#c9a24b', '#b3262e', '#fbf4e6'] });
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
        : result.recipientWithdrawn ? <div className="recipient-card"><Heart size={34} /><h2>Plans changed, kindness stays.</h2><p>Your match stepped away. The host will make sure nobody is left out.</p></div>
          : <div className="recipient-card"><div className="recipient-label">You’re gifting to</div><h2>{result.recipient.displayName}</h2>
            <p className="recipient-budget">Gift budget · ₹{result.budgetMin} – ₹{result.budgetMax}</p>
            <div className="recipient-wishlist"><h3>A few things they’d love</h3>
              {result.recipient.wishlist?.length ? <ul>{result.recipient.wishlist.map((item, index) => <li key={index}>{item}</li>)}</ul> : <p>No wishlist shared. A thoughtful surprise is perfect.</p>}
              {result.recipient.winterWishText && <p className="callout">Their winter wish: “{result.recipient.winterWishText}”</p>}
            </div>
          </div>}
      {error && <p className="inline-error" role="alert">{error}</p>}
      {result && <Button as={Link} to={`/groups/${id}`}>Back to your group <ArrowRight size={15} /></Button>}
    </Card>
    <p className="privacy-caption">Your match is private. Only you see this reveal.</p>
  </PageFrame>;
}
export function WarmthPage() { const {id}=useParams(); const me=useAsync(()=>api.getMe(id),[id]); const others=useAsync(()=>api.getWishes(id),[id]); const [text,setText]=useState(''); const [notice,setNotice]=useState(''); useEffect(()=>{if(me.data)setText(me.data.winterWish?.text||'');},[me.data]); return <PageFrame title="A little winter warmth." subtitle="Small wishes, quietly made possible.">{me.busy||others.busy?<Spinner/>:(me.error||others.error)?<ErrorState message={me.error||others.error}/>:<><Card className="form-card"><span className="eyebrow">My winter wish</span><textarea className="wish-textarea" maxLength={140} value={text} disabled={me.data.winterWish?.status==='PLEDGED'} onChange={e=>setText(e.target.value)} placeholder="Something small that would make winter brighter…"/><div className="form-actions"><span>{text.length}/140 {me.data.winterWish?.status==='PLEDGED'?'· already pledged':''}</span><Button disabled={me.data.winterWish?.status==='PLEDGED'} onClick={async()=>{try{await api.putWish(id,{text:text||null});setNotice('Your wish is saved.');me.refresh();}catch(e){setNotice(e.message);}}}>Save wish</Button></div></Card><div className="section-heading warmth-heading"><span className="eyebrow">Pass a little warmth on</span><h2>Someone’s small wish.</h2><p>Pledges are anonymous. The wisher never sees who made one.</p></div><div className="group-grid">{others.data.wishes.map(w=><Card className="wish-card" key={w.memberRef}><span className="avatar">{w.displayName.slice(0,1)}</span><span className="eyebrow">A wish from {w.displayName}</span><p>“{w.text}”</p><Button variant="quiet" disabled={w.status==='PLEDGED'&&!w.pledgedByMe} onClick={async()=>{try{await api.pledgeWish(id,w.memberRef,!w.pledgedByMe);others.refresh();}catch(e){setNotice(e.message);}}}>{w.pledgedByMe?'Unpledge':w.status==='PLEDGED'?'Already pledged':'I can help'}</Button></Card>)}</div>{notice&&<p className="success-copy" role="status">{notice}</p>}</>}</PageFrame>; }

export function KindnessPage() { const {id}=useParams(); const {data,error,busy,refresh}=useAsync(()=>api.getKindness(id),[id]); const completed=data?.completedChallengeIds||[]; return <PageFrame title="Kindness looks good on you." subtitle="Small acts make the season warmer. This progress is just for you.">{busy?<Spinner/>:error?<ErrorState message={error} onRetry={refresh}/>:<div className="kindness-grid">{KINDNESS_CHALLENGES.map((task,index)=>{const done=completed.includes(task.id);return <Card className={`kindness-card ${done?'is-done':''}`} key={task.id}><span className="step-number">0{index+1}</span><span className="step-icon"><Heart size={18}/></span><h3>{task.title}</h3><Button variant={done?'quiet':'primary'} onClick={async()=>{await api.completeChallenge(id,task.id);refresh();}}>{done?<><Check size={15}/> Done</>:'Mark as done'}</Button></Card>;})}</div>}</PageFrame>; }
