import { lazy, Suspense, useEffect, useState } from 'react'
const Dashboard = lazy(() => import('./pages/Dashboard'))
import { supabase } from './services/supabase'
import { ThemeControl } from './components/ThemeControl'

export default function App() {
  const [session, setSession] = useState(null)
  const [loading, setLoading] = useState(true)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!supabase) { setLoading(false); return }
    let active = true
    let authChanged = false
    supabase.auth.getSession().then(({ data, error }) => {
      if (!active || authChanged) return
      if (error) setMessage('Unable to restore your session.')
      setSession(data.session); setLoading(false)
    })
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, next) => {
      if (active) { authChanged = true; setSession(next); setLoading(false) }
    })
    return () => { active = false; subscription.unsubscribe() }
  }, [])
  async function authenticate(register) {
    setBusy(true); setMessage('')
    try {
      const { data, error } = register
        ? await supabase.auth.signUp({ email, password })
        : await supabase.auth.signInWithPassword({ email, password })
      if (error) setMessage('Authentication failed. Check your details and try again.')
      else if (register && !data.session) setMessage('Check your email to confirm your account before signing in.')
    } catch { setMessage('Authentication service is unavailable.') }
    finally { setBusy(false) }
  }
  if (loading) return <main className="p-10">Loading session…</main>
  if (!supabase) return <main className="p-10">Public Supabase frontend configuration is required.</main>
  async function signOut(){setMessage('');try{const {error}=await supabase.auth.signOut();if(error)throw error;setPassword('');window.history.replaceState(null,'',window.location.pathname)}catch{setMessage('Unable to sign out. Please try again.')}}
  if (session) return <>{message && <p role="alert" className="ax-global-alert">{message}</p>}<Suspense fallback={<main role="status" className="p-10">Loading your workspace…</main>}><Dashboard key={session.user.id} account={session.user} onSignOut={signOut}/></Suspense></>
  return <main className="ax-auth"><section className="ax-auth-story"><p className="ax-eyebrow">TEAM E.D.I.T.H. / AGENTX</p><h1>Stop Answering.<br/><span>Start Executing.</span></h1><p>Your autonomous revenue teammate. Coordinated intelligence, evidence-bound decisions and human-approved sandbox execution.</p><div className="ax-auth-line">Research → Plan → Review → Execute → Verify</div><small>Controlled release · Live business mutations disabled</small></section><section className="ax-auth-card"><div className="ax-auth-appearance"><ThemeControl/></div><p className="ax-eyebrow">YOUR WORKSPACE AWAITS</p><h2>Welcome to AgentX</h2><p className="ax-muted">Sign in to your private workspace.</p><form onSubmit={e => { e.preventDefault(); authenticate(false) }} className="ax-auth-form"><label>Email address<input aria-label="Email" autoComplete="username" type="email" required value={email} onChange={e=>setEmail(e.target.value)} placeholder="you@company.com"/></label><label>Password<input aria-label="Password" autoComplete="current-password" type="password" required value={password} onChange={e=>setPassword(e.target.value)} placeholder="Your password"/></label><button disabled={busy} className="ax-button-primary">{busy?'Connecting…':'Sign in to AgentX'}</button><button type="button" disabled={busy || !email || !password} onClick={()=>authenticate(true)} className="ax-button-secondary">Create an account</button></form>{message && <p role="status" className="ax-alert">{message}</p>}<p className="ax-auth-note">Authentication is provided by Supabase. Your identity and record access are verified by the backend.</p></section></main>
}
