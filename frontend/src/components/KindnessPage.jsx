import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { Check, Heart, Plus, Trash2 } from 'lucide-react';
import * as api from '../services/api.js';
import { Button, Card, Input, Spinner } from './index.jsx';

export function KindnessPage() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState([]);
  const [newTitle, setNewTitle] = useState('');
  const [readOnly, setReadOnly] = useState(false);
  async function load() {
    setError('');
    try {
      const [state, group] = await Promise.all([api.getKindness(id), api.getGroup(id)]);
      setData(state); setReadOnly(group.status === 'COMPLETED'); setEditing(false);
    } catch (err) { setError(err.message || 'Could not load kindness tasks.'); }
  }
  useEffect(() => { load(); }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  const tasks = (data?.challenges || []).map(task => ({ id: task.challengeId, title: task.text }));
  const completed = (data?.completedChallengeIds || []).filter(taskId => tasks.some(task => task.id === taskId));
  async function complete(taskId) {
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await api.completeChallenge(id, taskId);
      setData(previous => ({ ...previous, completedChallengeIds: result.kindnessCompleted }));
      setNotice('Kind act saved to your private progress.');
    } catch (err) { setError(err.message || 'Could not save progress.'); }
    finally { setBusy(false); }
  }
  function add() {
    const title = newTitle.trim();
    if (!title || draft.length >= 50) return;
    setDraft([...draft, { id: 'custom-' + crypto.randomUUID().replaceAll('-', ''), title }]); setNewTitle('');
  }
  async function save() {
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await api.putKindness(id, draft, data.version);
      setData(result); setEditing(false); setNewTitle(''); setNotice('Your private kindness list was saved.');
    } catch (err) { setError(err.message || 'Could not save your list.'); }
    finally { setBusy(false); }
  }
  return <main className="content-wrap"><div className="page-heading"><span className="eyebrow"><span/> Your winter circle</span>
    <h1>Kindness looks good on you.</h1><p>Small acts make the season warmer. This progress is just for you.</p></div>
    {!data && !error && <Spinner/>}
    {error && <div className="inline-error" role="alert">{error} <button onClick={load}>Reload list</button></div>}
    {notice && <p className="success-copy" role="status">{notice}</p>}
    {data && <>
      <p className="kindness-progress" role="status">{completed.length} of {tasks.length} kind acts completed · only you can see this progress</p>
      {!readOnly && !editing && <Button variant="quiet" onClick={() => { setDraft(tasks.map(task => ({ ...task }))); setEditing(true); setError(''); setNotice(''); }}>Edit kindness list</Button>}
      {editing ? <Card className="form-card">
        <h2>Edit your private list</h2>
        {draft.map((task, index) => <div className="inline-add" key={task.id}>
          <Input id={'task-' + task.id} label={'Task ' + (index + 1)} value={task.title} maxLength={120} onChange={e => setDraft(draft.map(item => item.id === task.id ? { ...item, title: e.target.value } : item))}/>
          <Button variant="quiet" onClick={() => setDraft(draft.filter(item => item.id !== task.id))}><Trash2 size={15}/> Delete</Button>
        </div>)}
        <div className="inline-add"><Input id="new-kindness" label="New kind act" value={newTitle} maxLength={120} onChange={e => setNewTitle(e.target.value)}/>
          <Button variant="quiet" disabled={!newTitle.trim() || draft.length >= 50} onClick={add}><Plus size={15}/> Add</Button></div>
        <div className="inline-actions"><Button disabled={busy || draft.some(task => !task.title.trim())} onClick={save}>Save list</Button>
          <Button variant="quiet" disabled={busy} onClick={() => { setEditing(false); setNewTitle(''); setError(''); }}>Cancel</Button></div>
      </Card> : <div className="kindness-grid">{tasks.map((task, index) => {
        const done = completed.includes(task.id);
        return <Card className={'kindness-card' + (done ? ' is-done' : '')} key={task.id}>
          <span className="step-number">{String(index + 1).padStart(2, '0')}</span><span className="step-icon"><Heart size={18}/></span>
          <h3>{task.title}</h3><Button variant={done ? 'quiet' : 'primary'} disabled={done || busy || readOnly} onClick={() => complete(task.id)}>
            {done ? <><Check size={15}/> Done</> : 'Mark as done'}</Button>
        </Card>;
      })}</div>}
    </>}
  </main>;
}
