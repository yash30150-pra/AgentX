import { useRef, useState } from 'react'
import { researchWeb } from '../services/api'
import { safeSourceUrl, submitResearch } from '../services/researchSubmission'

export default function WebResearch() {
  const [query,setQuery]=useState('')
  const [credential,setCredential]=useState('')
  const [consent,setConsent]=useState(false)
  const [busy,setBusy]=useState(false)
  const [result,setResult]=useState(null)
  const [error,setError]=useState('')
  const submitting=useRef(false)
  async function submit(event) {
    event.preventDefault()
    if (submitting.current || !consent || !query.trim() || !credential) return
    submitting.current=true
    setBusy(true); setResult(null); setError('')
    try {
      setResult(await submitResearch({query,credential,consent,clearCredential:()=>setCredential(''),request:researchWeb}))
    } catch { setError('Web research could not be completed. Check access, configuration and provider availability.') }
    finally { submitting.current=false; setBusy(false); setConsent(false) }
  }
  return <div className="mt-6 border-t border-slate-700 pt-5">
    <h3 className="font-semibold">Web research</h3>
    <p className="mt-2 text-sm text-slate-400">External sources are untrusted evidence. Review their accuracy and authority before use. Official-source preference is not guaranteed.</p>
    <form onSubmit={submit} className="mt-3 space-y-3">
      <input required disabled={busy} aria-label="Research query" maxLength={400} value={query} onChange={e=>setQuery(e.target.value)} placeholder="Research query" className="w-full rounded bg-slate-900 p-3"/>
      <input required disabled={busy} aria-label="Tavily API key" type="password" autoComplete="off" maxLength={512} value={credential} onChange={e=>setCredential(e.target.value)} placeholder="Tavily key for this request" className="w-full rounded bg-slate-900 p-3"/>
      <label className="flex gap-2 text-sm"><input disabled={busy} type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/>I consent to sending this query and API key to Tavily.</label>
      <button disabled={busy || !consent || !query.trim() || !credential} className="rounded bg-blue-600 px-4 py-2 disabled:opacity-50">{busy?'Researching…':'Search web'}</button>
    </form>
    {busy && <p role="status">Searching external sources…</p>}
    {error && <p role="alert" className="mt-3 text-rose-300">{error}</p>}
    {result && <div className="mt-4 space-y-3" aria-live="polite"><p className="text-sm">Tavily research · untrusted evidence</p>{result.sources?.length ? result.sources.map((source,index)=>{
      const href=safeSourceUrl(source.url)
      return <article key={index} className="rounded bg-slate-900 p-3"><h4>{href ? <a href={href} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" className="text-blue-300 underline">{source.title}</a> : source.title}</h4><p className="mt-2 whitespace-pre-wrap text-sm text-slate-300">{source.excerpt}</p></article>
    }) : <p>No sources returned.</p>}</div>}
  </div>
}
