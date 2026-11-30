import React, { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, NavLink, Route, Routes, useNavigate, useParams } from 'react-router-dom'
import { Activity, ArrowLeft, ArrowRight, Brain, Check, Clock3, Layers3, Play, Plus, RotateCcw, Sparkles, Target, Trophy, X } from 'lucide-react'
import './styles.css'

const api = async (path, options = {}) => {
  const response = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: 'Request failed' }))
    throw new Error(body.detail || 'Request failed')
  }
  return response.json()
}

function Shell() {
  return <div className="app-shell">
    <aside className="sidebar">
      <Link className="brand" to="/"><span className="brand-mark"><Brain size={22}/></span><span>Brain Gym</span></Link>
      <nav>
        <NavLink to="/" end><Activity size={18}/>Overview</NavLink>
        <NavLink to="/sessions/new"><Plus size={18}/>New session</NavLink>
        <NavLink to="/sessions"><Layers3 size={18}/>My sessions</NavLink>
        <NavLink to="/review"><Target size={18}/>Due reviews</NavLink>
      </nav>
      <div className="sidebar-foot"><span className="status-dot"/>Local study engine</div>
    </aside>
    <main className="main-content">
      <Routes>
        <Route path="/" element={<Dashboard/>}/>
        <Route path="/sessions/new" element={<NewSession/>}/>
        <Route path="/sessions" element={<Sessions/>}/>
        <Route path="/sessions/:sessionId/questions/:questionId" element={<Question/>}/>
        <Route path="/sessions/:sessionId/summary" element={<Summary/>}/>
        <Route path="/review" element={<DueReviews/>}/>
        <Route path="*" element={<Dashboard/>}/>
      </Routes>
    </main>
  </div>
}

function PageHeader({ eyebrow, title, action }) {
  return <header className="page-header"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1></div>{action}</header>
}

function Dashboard() {
  const [sessions, setSessions] = useState([])
  const [due, setDue] = useState([])
  useEffect(() => { api('/sessions/resume').then(d => setSessions(d.sessions)).catch(() => {}); api('/review/due').then(d => setDue(d.due_items)).catch(() => {}) }, [])
  const completed = sessions.filter(s => s.status === 'complete').length
  const active = sessions.filter(s => s.status === 'in_progress').length
  return <>
    <PageHeader eyebrow="Learning dashboard" title="Good to see you again" action={<Link className="primary-button" to="/sessions/new"><Plus size={18}/> New session</Link>} />
    <section className="metric-grid">
      <MetricCard icon={<Layers3/>} label="Active sessions" value={active}/>
      <MetricCard icon={<Check/>} label="Completed" value={completed}/>
      <MetricCard icon={<Clock3/>} label="Due for review" value={due.length}/>
    </section>
    <div className="dashboard-grid">
      <section className="card recent-card">
        <div className="card-heading"><div><p className="eyebrow">Continue learning</p><h2>Recent sessions</h2></div><Link to="/sessions">View all <ArrowRight size={15}/></Link></div>
        {sessions.length ? <div className="session-list">{sessions.slice(0,4).map(session => <SessionRow key={session.id} session={session} onClosed={id => setSessions(previous => previous.map(item => item.id === id ? {...item, status: 'closed'} : item))}/>)}</div> : <EmptyState title="No sessions yet" text="Create your first reading session."/>}
      </section>
      <section className="card practice-card">
        <span className="glow-icon"><Sparkles/></span><p className="eyebrow">Spaced practice</p><h2>Keep the momentum</h2><p>{due.length ? `${due.length} concepts are ready for another pass.` : 'No reviews are due right now.'}</p><Link className="secondary-button" to="/review">Review due items <ArrowRight size={16}/></Link>
      </section>
    </div>
  </>
}

function MetricCard({ icon, label, value }) {
  return <article className="metric-card"><span className="metric-icon">{icon}</span><div><p>{label}</p><strong>{value}</strong></div></article>
}

function EmptyState({ title, text }) {
  return <div className="empty-state"><span><Brain/></span><h3>{title}</h3><p>{text}</p></div>
}

function SessionRow({ session, onClosed }) {
  const destination = session.status === 'closed' ? `/sessions/${session.id}/summary` : (session.continue_question_id ? `/sessions/${session.id}/questions/${session.continue_question_id}` : `/sessions/${session.id}/summary`)
  const closeSession = async event => {
    event.preventDefault()
    event.stopPropagation()
    if (!window.confirm(`Close session ${session.id}?`)) return
    try {
      await api(`/sessions/${session.id}/close`, { method: 'POST', body: '{}' })
      onClosed?.(session.id)
    } catch (err) {
      window.alert(err.message)
    }
  }
  return <div className="session-row-wrap"><Link className="session-row" to={destination}><span className="session-letter">{session.title?.charAt(0)?.toUpperCase?.() || 'B'}</span><div className="session-info"><strong>{session.title}</strong><span>{session.mode} · {session.answered_count} answered</span></div><span className={`status-pill ${session.status}`}>{session.status.replace('_',' ')}</span><ArrowRight className="row-arrow" size={17}/></Link>{session.status === 'in_progress' && <button type="button" className="close-session-button" title="Close session" onClick={closeSession}><X size={15}/> Close</button>}</div>
}

function NewSession() {
  const navigate = useNavigate()
  const [form, setForm] = useState({ url:'', youtube:'', file:'', text:'', questions:5, offline_grading:false, mode:'offline', practice_mode:'offline', spaced_practice:false, dialog:false, dialog_max_turns:3, dialog_min_improvement:0.25, dialog_tone:'supportive', deep_discussion:false, multi_persona:false, persona_selection:['tutor','peer','challenger'], persona_max_turns:3 })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const update = event => setForm(previous => {
    const next = { ...previous, [event.target.name]: event.target.type === 'checkbox' ? event.target.checked : event.target.value }
    if (next.mode === 'live' || (next.mode === 'mixed' && next.practice_mode === 'live')) next.offline_grading = false
    return next
  })
  const submit = async event => {
    event.preventDefault(); setBusy(true); setError('')
    try {
      const result = await api('/sessions', { method:'POST', body: JSON.stringify({ ...form, questions:Number(form.questions) }) })
      const questionId = await firstQuestion(result.session_id)
      navigate(questionId ? `/sessions/${result.session_id}/questions/${questionId}` : `/sessions/${result.session_id}/summary`)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const firstQuestion = async sessionId => {
    const summary = await api(`/sessions/${sessionId}/summary`)
    const pending = summary.questions?.find(question => question.status === 'pending')
    if (pending) return pending.id
    return null
  }
  return <>
    <PageHeader eyebrow="Create session" title="Choose your source" action={<Link className="back-button" to="/"><ArrowLeft size={17}/> Back</Link>} />
    <form className="create-layout" onSubmit={submit}>
      <section className="card source-card"><div className="card-heading"><div><p className="eyebrow">Article source</p><h2>Add material</h2></div></div>
        <div className="source-tabs"><label><span>Text</span><textarea name="text" value={form.text} onChange={update} rows={9} placeholder="Paste an article, notes, or transcript here..."/></label>
          <div className="source-grid"><label>Web URL<input name="url" value={form.url} onChange={update} placeholder="https://example.com/article"/></label><label>YouTube<input name="youtube" value={form.youtube} onChange={update} placeholder="YouTube URL"/></label><label>Local file<input name="file" value={form.file} onChange={update} placeholder="C:\\articles\\reading.txt"/></label></div>
        </div>
      </section>
      <aside className="card settings-card"><p className="eyebrow">Practice setup</p><h2>Session settings</h2>
        <label>Mode<select name="mode" value={form.mode} onChange={update}><option value="offline">Offline</option><option value="live">Live</option><option value="mixed">Mixed</option></select></label>
        {form.mode === 'mixed' && <label><span>Mixed practice<small>Generate once, then continue in live or offline practice</small></span><select name="practice_mode" value={form.practice_mode} onChange={update}><option value="offline">Offline — local/NLP grading</option><option value="live">Live — LLM grading and retries</option></select></label>}
        <label>Questions per round<input type="number" name="questions" min="1" max="20" value={form.questions} onChange={update}/></label>
        <label className="toggle-row"><span><strong>Offline grading</strong><small>{form.mode === 'live' || (form.mode === 'mixed' && form.practice_mode === 'live') ? 'Live practice always uses LLM grading' : 'Grade locally, without an API call'}</small></span><input type="checkbox" name="offline_grading" checked={form.offline_grading} disabled={form.mode === 'live' || (form.mode === 'mixed' && form.practice_mode === 'live')} onChange={update}/></label>
        <label className="toggle-row"><span><strong>Spaced practice</strong><small>Schedule missed concepts for later review</small></span><input type="checkbox" name="spaced_practice" checked={form.spaced_practice} onChange={update}/></label>
        <label className="toggle-row"><span><strong>Adaptive dialog</strong><small>Nudge weak answers and allow revisions</small></span><input type="checkbox" name="dialog" checked={form.dialog} onChange={update}/></label>
        {form.dialog && <><label>Coach turns<input type="number" name="dialog_max_turns" min="1" max="10" value={form.dialog_max_turns} onChange={update}/></label><label>Coach tone<select name="dialog_tone" value={form.dialog_tone} onChange={update}><option value="supportive">Supportive</option><option value="direct">Direct</option></select></label><label className="toggle-row"><span><strong>Deep discussion</strong><small>Continue with a source-grounded follow-up after coaching</small></span><input type="checkbox" name="deep_discussion" checked={form.deep_discussion} onChange={update}/></label><label className="toggle-row"><span><strong>Multi-persona round</strong><small>Tutor, peer, and challenger in a moderated discussion</small></span><input type="checkbox" name="multi_persona" checked={form.multi_persona} onChange={update}/></label>{form.multi_persona && <><label>Personas<select multiple name="persona_selection" value={form.persona_selection} onChange={event => setForm({...form, persona_selection:Array.from(event.target.selectedOptions, option => option.value)})}><option value="tutor">Tutor</option><option value="peer">Peer</option><option value="challenger">Challenger</option></select></label><label>Persona turns<input type="number" name="persona_max_turns" min="1" max="10" value={form.persona_max_turns} onChange={update}/></label></>}</>}
        {error && <div className="error-message">{error}</div>}<button className="primary-button full-button" disabled={busy}>{busy ? 'Preparing…' : <><Play size={17}/> Generate session</>}</button>
      </aside>
    </form>
  </>
}

function Sessions() {
  const [sessions, setSessions] = useState([])
  useEffect(() => { api('/sessions/resume').then(d => setSessions(d.sessions)).catch(() => {}) }, [])
  return <><PageHeader eyebrow="Learning history" title="My sessions" action={<Link className="primary-button" to="/sessions/new"><Plus size={18}/> New session</Link>} /><section className="card"><div className="session-list">{sessions.length ? sessions.map(session => <SessionRow key={session.id} session={session} onClosed={id => setSessions(previous => previous.map(item => item.id === id ? {...item, status: 'closed'} : item))}/>) : <EmptyState title="Nothing here yet" text="New sessions will appear here."/>}</div></section></>
}

function Question() {
  const { sessionId, questionId } = useParams(); const navigate = useNavigate()
  const [data, setData] = useState(null); const [answer, setAnswer] = useState(''); const [result, setResult] = useState(null); const [busy, setBusy] = useState(false); const [error, setError] = useState('')
  useEffect(() => { setResult(null); setAnswer(''); api(`/sessions/${sessionId}/questions/${questionId}`).then(setData).catch(err => setError(err.message)) }, [sessionId, questionId])
  const submit = async event => { event.preventDefault(); setBusy(true); setError(''); try { const response = await api(`/sessions/${sessionId}/questions/${questionId}/answer`, { method:'POST', body:JSON.stringify({answer}) }); setResult(response); setData(previous => previous ? {...previous, attempt_history:response.attempt_history, dialog_state:response.dialog_state, dialog_turns:response.dialog_turns} : previous) } catch (err) { setError(err.message) } finally { setBusy(false) } }
  const skipDialog = async () => { setBusy(true); setError(''); try { const response = await api(`/sessions/${sessionId}/questions/${questionId}/dialog/skip`, {method:'POST', body:'{}'}); setResult(response); setData(previous => previous ? {...previous, dialog_state:response.dialog_state, dialog_turns:response.dialog_turns} : previous) } catch (err) { setError(err.message) } finally { setBusy(false) } }
  const startDiscussion = async () => { setBusy(true); setError(''); try { const response = await api(`/sessions/${sessionId}/questions/${questionId}/dialog/discuss`, {method:'POST', body:JSON.stringify({})}); setResult(response); setData(previous => previous ? {...previous, dialog_state:response.dialog_state, dialog_turns:response.dialog_turns} : previous) } catch (err) { setError(err.message) } finally { setBusy(false) } }
  const startPersonas = async () => { setBusy(true); setError(''); try { const response = await api(`/sessions/${sessionId}/questions/${questionId}/dialog/personas`, {method:'POST', body:JSON.stringify({})}); setResult(response); setData(previous => previous ? {...previous, dialog_state:response.dialog_state, dialog_turns:response.dialog_turns} : previous) } catch (err) { setError(err.message) } finally { setBusy(false) } }
  const copyAnswer = text => { setAnswer(text); document.querySelector('.answer-input')?.focus() }
  if (error) return <div className="card state-card"><h2>Unable to open question</h2><p>{error}</p></div>
  if (!data) return <div className="loading-state"><span/>Loading question…</div>
  const question = data.question
  return <>
    <PageHeader eyebrow={`Session ${sessionId}`} title="Active recall" action={<Link className="back-button" to={`/sessions/${sessionId}/summary`}>Summary <ArrowRight size={17}/></Link>} />
    <div className="question-layout">
      <section className="card question-card"><div className="question-meta"><span className="pill">{question.level}</span><span>Question {question.question_index}</span></div><h2>{question.question_text}</h2>
        {result && <ScoreCard grade={result.grade}/>}{(result?.dialog || data.dialog_turns?.length) && <CoachCard result={result} turns={data.dialog_turns} onSkip={skipDialog} onDiscuss={startDiscussion} onPersonas={startPersonas} busy={busy}/>}<form onSubmit={submit}>
          <label>Your answer<textarea className="answer-input" value={answer} onChange={event => setAnswer(event.target.value)} rows={8} placeholder="Explain the idea in your own words…" required/></label>
          <div className="answer-actions"><button className="primary-button" disabled={busy}>{busy ? 'Scoring…' : <><Check size={18}/> Submit answer</>}</button>{result?.next_question_id && <button type="button" className="secondary-button" onClick={() => navigate(`/sessions/${sessionId}/questions/${result.next_question_id}`)}>Next question <ArrowRight size={16}/></button>}{result && !result.next_question_id && <button type="button" className="secondary-button" onClick={() => navigate(`/sessions/${sessionId}/summary`)}>View summary <Trophy size={16}/></button>}</div>
        </form>
      </section>
      <aside className="card history-card"><p className="eyebrow">Attempt history</p><h2>Previous answers</h2>{data.attempt_history?.length ? data.attempt_history.map(attempt => <article className="history-item" key={attempt.attempt_id}><div><strong>Attempt {attempt.attempt_no}</strong><span>{attempt.overall_score == null ? 'Not scored' : `${Number(attempt.overall_score).toFixed(1)}/5`}</span></div>{attempt.source_session_id && attempt.source_session_id !== Number(sessionId) && <small>From session {attempt.source_session_id}</small>}<p>{attempt.answer_text}</p>{attempt.feedback && <small>{attempt.feedback}</small>}<button type="button" onClick={() => copyAnswer(attempt.answer_text)}><RotateCcw size={14}/> Copy & adjust</button></article>) : <p className="muted">No previous attempts for this question.</p>}</aside>
    </div>
  </>
}

function ScoreCard({ grade = {} }) {
  if (!Object.keys(grade).length) return null
  const metrics = [['Correctness',grade.correctness],['Completeness',grade.completeness],['Clarity',grade.clarity],['Evidence',grade.evidence_use]]
  return <article className="score-card"><div className="score-overview"><span className="score-ring">{Number(grade.overall_score||0).toFixed(1)}</span><div><p>Overall score</p><strong>{Number(grade.overall_score||0)>=4?'Strong answer':Number(grade.overall_score||0)>=3?'Good foundation':'Needs another pass'}</strong></div></div><div className="score-metrics">{metrics.map(([name,value]) => <div key={name}><span>{name}</span><strong>{Number(value||0).toFixed(1)}</strong><i><b style={{width:`${Math.min(100,Number(value||0)*20)}%`}}/></i></div>)}</div>{grade.feedback&&<p className="feedback"><Sparkles size={16}/>{grade.feedback}</p>}</article>
}

function CoachCard({ result, turns = [], onSkip, onDiscuss, onPersonas, busy }) {
  const dialog = result?.dialog
  const coachTurns = turns.filter(turn => turn.role === 'coach')
  const latest = dialog || coachTurns[coachTurns.length - 1]
  const message = dialog?.message || latest?.content
  if (!message) return null
  const active = dialog?.status === 'active' || dialog?.phase === 'nudge' || dialog?.phase === 'hint' || dialog?.phase === 'guided_clue'
  const completed = dialog?.status === 'completed' || dialog?.status === 'skipped' || dialog?.phase === 'turn_limit' || dialog?.phase === 'skipped'
  const discussionActive = dialog?.phase === 'discussion'
  return <article className="coach-card"><div className="coach-heading"><span className="glow-icon"><Sparkles/></span><div><p className="eyebrow">Coach</p><strong>{dialog?.phase?.replace('_',' ') || 'Dialog'}</strong></div>{typeof dialog?.remaining_turns === 'number' && <span className="pill">{dialog.remaining_turns} revisions left</span>}</div><p>{message}</p>{active && <button type="button" className="secondary-button" onClick={onSkip} disabled={busy}>Skip & continue</button>}{completed && onDiscuss && <button type="button" className="secondary-button" onClick={onDiscuss} disabled={busy}>{discussionActive ? 'Start another prompt' : 'Explore deeper'}</button>}{completed && onPersonas && <button type="button" className="secondary-button" onClick={onPersonas} disabled={busy}>Start persona round</button>}</article>
}

function DueReviews() {
  const [due, setDue] = useState([]); const [busyMode, setBusyMode] = useState(''); const [error,setError]=useState(''); const navigate=useNavigate()
  useEffect(() => { api('/review/due').then(d=>setDue(d.due_items)).catch(err=>setError(err.message)) }, [])
  const start = async (mode) => { setBusyMode(mode); setError(''); try { const result=await api('/review/due',{method:'POST',body:JSON.stringify({questions:5,offline_grading:mode==='offline',mode})}); navigate(`/sessions/${result.session_id}/questions/${result.first_question_id}`) } catch(err){setError(err.message)} finally{setBusyMode('')} }
  return <><PageHeader eyebrow="Retention plan" title="Due reviews" action={<div className="review-actions"><button className="secondary-button" disabled={busyMode||!due.length} onClick={()=>start('offline')}><Target size={17}/>{busyMode==='offline'?'Preparing…':'Start offline review'}</button><button className="primary-button" disabled={busyMode||!due.length} onClick={()=>start('live')}><Target size={17}/>{busyMode==='live'?'Preparing…':'Start online review'}</button></div>} /><section className="card due-card">{error&&<div className="error-message">{error}</div>}<div className="due-summary"><span className="glow-icon"><Target/></span><div><p>Ready for practice</p><strong>{due.length} concepts</strong></div></div>{due.length?<div className="due-list">{due.map(item=><article key={item.id}><span className="due-dot"/><div><strong>{item.concept_key}</strong><small>Reviewed {item.review_count} times · {Math.round((item.mastery_score||0)*100)}% mastery</small></div><span className="pill">Due</span></article>)}</div>:<EmptyState title="All caught up" text="No weak points are currently due."/>}</section></>
}

function Summary() {
  const { sessionId }=useParams(); const [summary,setSummary]=useState(null); const [error,setError]=useState('')
  useEffect(()=>{api(`/sessions/${sessionId}/summary`).then(setSummary).catch(err=>setError(err.message))},[sessionId])
  if(error)return <div className="card state-card"><h2>Summary unavailable</h2><p>{error}</p></div>; if(!summary)return <div className="loading-state"><span/>Loading summary…</div>
  const s=summary
  return <><PageHeader eyebrow={`Session ${sessionId}`} title="Session summary" action={<Link className="primary-button" to="/"><Activity size={17}/>Dashboard</Link>} /><section className="summary-layout"><article className="card progress-card"><div className="progress-heading"><span>Completion</span><strong>{s.progress_percent}%</strong></div><div className="progress-track"><i style={{width:`${s.progress_percent}%`}}/></div><div className="summary-metrics"><div><span>Answered</span><strong>{s.completed_count}</strong></div><div><span>Pending</span><strong>{s.pending_count}</strong></div><div><span>Average</span><strong>{Number(s.average_score||0).toFixed(1)}</strong></div><div><span>Strong</span><strong>{s.strong_count}</strong></div></div></article>
    <article className="card"><p className="eyebrow">Rubric averages</p><h2>Performance</h2><div className="rubric-list">{Object.entries(s.rubric_averages||{}).map(([name,value])=><div key={name}><div><span>{name.replace('_',' ')}</span><strong>{Number(value).toFixed(1)}</strong></div><i><b style={{width:`${Number(value)*20}%`}}/></i></div>)}</div></article>
    <article className="card weak-card"><p className="eyebrow">Focus areas</p><h2>Weak points</h2>{s.weak_points?.length?<div className="tag-list">{s.weak_points.map(point=><span key={point}>{point}</span>)}</div>:<p className="muted">No weak points recorded.</p>}</article></section>
    {s.grades?.length&&<section className="card"><div className="card-heading"><div><p className="eyebrow">Recent results</p><h2>Question breakdown</h2></div></div><div className="grade-list">{s.grades.map(item=><article key={item.question_id}><div><span className="pill">{item.level}</span><strong>{item.question_text}</strong></div><span className="grade-score">{Number(item.overall_score||0).toFixed(1)}</span></article>)}</div></section>}
  </>
}

createRoot(document.getElementById('root')).render(<StrictMode><BrowserRouter><Shell/></BrowserRouter></StrictMode>)
