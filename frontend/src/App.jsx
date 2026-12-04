import { useEffect, useState } from 'react'
import Dashboard from './pages/Dashboard'
import { supabase } from './services/supabase'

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
  if (session) return <><div className="mx-auto flex max-w-7xl justify-end px-5 pt-4"><button onClick={() => supabase.auth.signOut()} className="text-sm text-blue-400">Sign out</button></div><Dashboard key={session.user.id}/></>
  return <main className="mx-auto mt-20 max-w-md rounded-2xl border border-slate-700 bg-[#111A2B] p-8"><h1 className="text-2xl font-bold">Sign in to AgentX</h1><form onSubmit={e => { e.preventDefault(); authenticate(false) }} className="mt-6 space-y-4"><input aria-label="Email" type="email" required value={email} onChange={e=>setEmail(e.target.value)} className="w-full rounded border border-slate-700 bg-[#080D18] p-3" placeholder="Email"/><input aria-label="Password" type="password" required value={password} onChange={e=>setPassword(e.target.value)} className="w-full rounded border border-slate-700 bg-[#080D18] p-3" placeholder="Password"/><button disabled={busy} className="rounded bg-blue-600 px-4 py-2">Sign in</button><button type="button" disabled={busy || !email || !password} onClick={()=>authenticate(true)} className="ml-4 text-blue-400">Create account</button></form>{message && <p role="status" className="mt-4 text-sm text-slate-300">{message}</p>}</main>
}
