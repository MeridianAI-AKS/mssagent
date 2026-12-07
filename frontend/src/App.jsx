import { useCallback, useEffect, useRef, useState } from 'react'

// Several requests can fail at once; ask for the passcode only once
let asking = null
function askPasscode() {
  asking ??= Promise.resolve().then(() => {
    const value = window.prompt('Enter the demo passcode')
    if (value) sessionStorage.setItem('passcode', value.trim())
    setTimeout(() => { asking = null }, 500)
    return Boolean(value)
  })
  return asking
}

async function api(path, body) {
  const request = () => fetch(`/api${path}`, {
    method: body ? 'POST' : 'GET',
    headers: { 'Content-Type': 'application/json', 'X-Passcode': sessionStorage.getItem('passcode') ?? '' },
    body: body && JSON.stringify(body),
  })
  let res = await request()
  if (res.status === 401 && await askPasscode()) res = await request()
  if (!res.ok) throw new Error(`Request failed (${res.status}). Check the inputs and that the backend is running.`)
  return res.json()
}

const TABS = ['Chat assistant', 'Email intake', 'Agent console', 'Audit log', 'Knowledge']
const STARTERS = [
  { title: 'Password', text: 'I forgot my password' },
  { title: 'Outlook', text: 'Outlook is not receiving email' },
  { title: 'VPN', text: 'My VPN will not connect' },
  { title: 'Teams', text: 'Teams microphone is not working' },
]
const clock = () => new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

const NAV = {
  'Chat assistant': { icon: 'M21 12a8 8 0 0 1-8 8H4l2-3a8 8 0 1 1 15-5z', hint: 'Guided L1 troubleshooting from knowledge articles' },
  'Email intake': { icon: 'M3 6h18v12H3zM3 7l9 7 9-7', hint: 'Classify, ticket and draft from a support email' },
  'Agent console': { icon: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z', hint: 'Tickets, approvals and success measures' },
  'Audit log': { icon: 'M6 3h9l4 4v14H6zM9 12h7M9 16h7', hint: 'How each request was processed' },
  Knowledge: { icon: 'M4 5a8 3 0 0 1 8 1 8 3 0 0 1 8-1v14a8 3 0 0 0-8 1 8 3 0 0 0-8-1zM12 6v14', hint: 'Articles the assistant is allowed to use' },
}

export default function App() {
  const [tab, setTab] = useState(TABS[0])
  const [user, setUser] = useState({ name: 'Demo User', email: 'demo.user@example.com' })

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><img src="/meridian-logo.png" alt="Meridian Data & AI" /></div>
        <p className="product">IT Service Desk</p>
        <nav>
          {TABS.map((t) => (
            <button key={t} className={t === tab ? 'active' : ''} aria-current={t === tab ? 'page' : undefined} onClick={() => setTab(t)}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d={NAV[t].icon} /></svg>
              {t}
            </button>
          ))}
        </nav>
        <footer>Prototype · sample articles · no sign-in · emails simulated</footer>
      </aside>
      <main>
        <div className="page-head">
          <h1>{tab}</h1>
          <p>{NAV[tab].hint}</p>
        </div>
        {/* Chat stays mounted so the conversation survives tab switches */}
        <div hidden={tab !== 'Chat assistant'}><Chat user={user} setUser={setUser} /></div>
        {tab === 'Email intake' && <Email />}
        {tab === 'Agent console' && <Console />}
        {tab === 'Audit log' && <Audit />}
        {tab === 'Knowledge' && <Knowledge />}
      </main>
    </div>
  )
}

function Chat({ user, setUser }) {
  const [messages, setMessages] = useState([])
  const [text, setText] = useState('')
  const [session, setSession] = useState(null)
  const state = useRef(null)
  const [busy, setBusy] = useState(false)
  const log = useRef(null)
  const conversation = useRef(0)

  useEffect(() => { log.current.scrollTop = log.current.scrollHeight }, [messages, busy])

  // Bumping the counter discards any reply still in flight for the old conversation
  const reset = () => { conversation.current += 1; state.current = null; setSession(null); setMessages([]); setText(''); setBusy(false) }

  async function send(message) {
    if (!message.trim() || busy) return
    const current = conversation.current
    setBusy(true)
    setText('')
    setMessages((m) => [...m, { from: 'user', reply: message, at: clock() }])
    let answer
    try {
      answer = await api('/chat', { ...user, message, sessionId: session, state: state.current })
    } catch (e) {
      answer = { reply: e.message }
    }
    if (current !== conversation.current) return
    if (answer.sessionId) { setSession(answer.sessionId); state.current = answer.state }
    setMessages((m) => [...m, { from: 'bot', ...answer, at: clock() }])
    setBusy(false)
  }

  return (
    <section className="card chat">
      <div className="chat-head">
        <span className="avatar bot-avatar">M</span>
        <div className="who">
          <strong>Meridian Assistant</strong>
          <span>Answers only from knowledge articles</span>
        </div>
        <details>
          <summary>{user.name || 'Set user'}</summary>
          <div className="card menu">
            <p>Simulated sign-in. Changing it starts a new conversation.</p>
            <label>Name<input value={user.name} onChange={(e) => { setUser({ ...user, name: e.target.value }); reset() }} /></label>
            <label>Email<input value={user.email} onChange={(e) => { setUser({ ...user, email: e.target.value }); reset() }} /></label>
          </div>
        </details>
        <button onClick={reset}>New chat</button>
      </div>

      <div className="log" ref={log} aria-live="polite">
        {messages.length === 0 && (
          <div className="welcome">
            <span className="avatar bot-avatar large">M</span>
            <h2>Hi {user.name.split(' ')[0] || 'there'}, what’s going wrong?</h2>
            <p>Pick a common issue or describe your own. If I can’t fix it, I’ll raise a ticket.</p>
            <div className="starters">
              {STARTERS.map((s) => (
                <button key={s.title} onClick={() => send(s.text)} disabled={busy}>
                  <b>{s.title}</b><span>{s.text}</span>
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <Message key={i} message={m} user={user} busy={busy} onPick={i === messages.length - 1 ? send : null} />
        ))}
        {busy && (
          <div className="row bot">
            <span className="avatar bot-avatar">M</span>
            <div className="bubble typing" aria-label="Assistant is typing"><i /><i /><i /></div>
          </div>
        )}
      </div>

      <form onSubmit={(e) => { e.preventDefault(); send(text) }}>
        <input value={text} maxLength={2000} onChange={(e) => setText(e.target.value)} placeholder="Describe your issue, or quote a ticket number…" aria-label="Message" />
        <button className="primary" disabled={busy || !text.trim()}>Send</button>
      </form>
    </section>
  )
}

function Message({ message: m, user, busy, onPick }) {
  const step = m.from === 'bot' && m.reply.match(/^Step (\d+) of (\d+): ([\s\S]*)$/)
  return (
    <div className={`row ${m.from}`}>
      <span className={`avatar ${m.from}-avatar`}>{m.from === 'bot' ? 'M' : (user.name[0] || '?').toUpperCase()}</span>
      <div className="content">
        <div className="bubble">
          {step && (
            <div className="progress">
              <span>Step {step[1]} of {step[2]}</span>
              <div>{Array.from({ length: Number(step[2]) }, (_, n) => <i key={n} className={n < Number(step[1]) ? 'on' : ''} />)}</div>
            </div>
          )}
          {step ? step[3] : m.reply}
          {m.source && <small>Source: {m.source}</small>}
          {m.ticketNumber && <div className="ticket">Ticket <b>{m.ticketNumber}</b></div>}
        </div>
        {onPick && m.options?.length > 0 && (
          <div className="chips">
            {m.options.map((o) => (
              <button key={o} className={o === 'That fixed it' ? 'primary' : ''} onClick={() => onPick(o)} disabled={busy}>{o}</button>
            ))}
          </div>
        )}
        <time>{m.at}</time>
      </div>
    </div>
  )
}

const SAMPLES = {
  'P3 with article': { subject: 'Password expired', body: 'My password expired and I need to reset it.' },
  'P1 outage': { subject: 'Production down', body: 'Our whole company is unable to access the subscription. No workaround.' },
  'No article': { subject: 'Printer issue', body: 'The third floor printer is jammed.' },
}

function Email() {
  const empty = { name: 'Ravi Kumar', email: 'ravi@contoso.example', company: 'Contoso', subject: '', body: '' }
  const [form, setForm] = useState(empty)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const field = (key) => ({ value: form[key], onChange: (e) => setForm({ ...form, [key]: e.target.value }), required: key !== 'company' })

  async function submit(e) {
    e.preventDefault()
    setError('')
    try { setResult(await api('/email', form)) } catch (err) { setError(err.message) }
  }

  const t = result?.ticket
  return (
    <div className="two">
      <form className="card" onSubmit={submit}>
        <h2>Simulate an incoming support email</h2>
        <div className="chips">
          {Object.entries(SAMPLES).map(([label, s]) => (
            <button type="button" key={label} onClick={() => setForm({ ...empty, ...s })}>{label}</button>
          ))}
        </div>
        <label>From (name)<input {...field('name')} /></label>
        <label>From (email)<input type="email" {...field('email')} /></label>
        <label>Company<input {...field('company')} /></label>
        <label>Subject<input {...field('subject')} /></label>
        <label>Message<textarea rows="5" {...field('body')} /></label>
        <button className="primary">Run workflow</button>
        {error && <p className="error">{error}</p>}
      </form>
      {t && (
        <section className="card">
          <h2>{t.ticketNumber} {result.action}</h2>
          <p><Badge value={t.priority} /> <Badge value={t.status} /></p>
          <p>Knowledge match: <b>{t.knowledgeMatch}</b></p>
          {t.status === 'Awaiting approval' && <p>A draft is waiting in the Agent console. Nothing has been sent.</p>}
          {t.status === 'Manual handling' && <p>Routed to {t.escalatedTo}: {t.remarks}.</p>}
        </section>
      )}
    </div>
  )
}

function useTickets() {
  const [tickets, setTickets] = useState([])
  const [metrics, setMetrics] = useState(null)
  const [error, setError] = useState('')
  const load = useCallback(async () => {
    try {
      const [t, m] = await Promise.all([api('/tickets'), api('/metrics')])
      setTickets(t); setMetrics(m); setError('')
    } catch (e) { setError(e.message) }
  }, [])
  useEffect(() => { load() }, [load])
  return { tickets, metrics, error, load }
}

const Badge = ({ value }) => <span className={`badge ${value.split(' ')[0].toLowerCase()}`}>{value}</span>

function Console() {
  const { tickets, metrics, error, load } = useTickets()
  const [openId, setOpenId] = useState(null)
  const open = tickets.find((t) => t.ticketNumber === openId)

  return (
    <>
      {error && <p className="error">{error}</p>}
      {metrics && (
        <div className="stats">
          {[['Tickets', metrics.total], ['Resolved by bot', metrics.resolvedByBot], ['Chat deflection', `${metrics.deflectionRate}%`],
            ['Escalated', metrics.escalated], ['Awaiting approval', metrics.pendingApproval]].map(([k, v]) => (
            <div className="card stat" key={k}><strong>{v}</strong><span>{k}</span></div>
          ))}
        </div>
      )}
      <div className="two wide-left">
        <section className="card scroll">
          <h2>Tickets</h2>
          <table>
            <thead><tr><th>Ticket</th><th>Subject</th><th>Channel</th><th>Priority</th><th>Status</th></tr></thead>
            <tbody>
              {tickets.map((t) => (
                <tr key={t.ticketNumber} className={t.ticketNumber === openId ? 'selected' : ''}>
                  <td><button className="link" onClick={() => setOpenId(t.ticketNumber)}>{t.ticketNumber}</button></td>
                  <td>{t.subject}</td><td>{t.channel}</td><td><Badge value={t.priority} /></td><td><Badge value={t.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          {tickets.length === 0 && <p>No tickets yet. Try the chat or email intake.</p>}
        </section>
        {open && <Detail key={open.ticketNumber} ticket={open} reload={load} />}
      </div>
    </>
  )
}

function Detail({ ticket, reload }) {
  const [draft, setDraft] = useState(ticket.draft ?? '')
  const [approver, setApprover] = useState('Support Lead')
  const [error, setError] = useState('')
  const pending = ticket.approvalStatus === 'Pending'

  async function decide(approved) {
    try {
      await api(`/tickets/${ticket.ticketNumber}/decision`, { approved, approver, draft })
      await reload()
    } catch (e) { setError(e.message) }
  }

  return (
    <section className="card">
      <h2>{ticket.ticketNumber}</h2>
      <p>{ticket.customerName} · {ticket.customerEmail}</p>
      <pre>{ticket.details}</pre>
      {ticket.followUps.map((f) => <pre key={f.at + f.text}>Follow-up: {f.text}</pre>)}
      {ticket.draft && (
        <>
          <label>{pending ? 'Draft response (editable)' : 'Draft response'}
            <textarea rows="11" value={draft} readOnly={!pending} onChange={(e) => setDraft(e.target.value)} />
          </label>
          <p>Approval: <b>{ticket.approvalStatus}</b> · Email: <b>{ticket.emailStatus}</b></p>
        </>
      )}
      {pending && (
        <>
          <label>Approver<input value={approver} onChange={(e) => setApprover(e.target.value)} /></label>
          <div className="actions">
            <button className="primary" disabled={!approver.trim()} onClick={() => decide(true)}>Approve and send</button>
            <button className="ghost" disabled={!approver.trim()} onClick={() => decide(false)}>Reject</button>
          </div>
        </>
      )}
      {error && <p className="error">{error}</p>}
    </section>
  )
}

const AUDIT = ['ticketNumber', 'customerName', 'customerEmail', 'aiProcessingStatus', 'knowledgeMatch', 'approvalStatus',
  'approvedBy', 'escalationStatus', 'escalatedTo', 'emailStatus', 'remarks']
const title = (key) => (key[0].toUpperCase() + key.slice(1)).replace('AiP', 'AIP')

function Audit() {
  const { tickets, error } = useTickets()
  return (
    <section className="card scroll">
      <h2>Support Ticket Audit Log</h2>
      {error && <p className="error">{error}</p>}
      <table>
        <thead><tr>{AUDIT.map((k) => <th key={k}>{title(k)}</th>)}</tr></thead>
        <tbody>{tickets.map((t) => <tr key={t.ticketNumber}>{AUDIT.map((k) => <td key={k}>{t[k] || '—'}</td>)}</tr>)}</tbody>
      </table>
    </section>
  )
}

function Knowledge() {
  const [articles, setArticles] = useState([])
  const [error, setError] = useState('')
  useEffect(() => { api('/knowledge').then(setArticles).catch((e) => setError(e.message)) }, [])
  return (
    <>
      {error && <p className="error">{error}</p>}
      <p>Sample articles for the demo. Replace them with approved MSS content.</p>
      <div className="grid">
        {articles.map((a) => (
          <article className="card" key={a.id}>
            <small>{a.id} · {a.area}</small>
            <h2>{a.title}</h2>
            <ol>{a.steps.map((s) => <li key={s}>{s}</li>)}</ol>
          </article>
        ))}
      </div>
    </>
  )
}
