import ProviderEvidenceReview from './ProviderEvidenceReview'
import { latestProviderRequest } from '../services/providerSubmission'
import { useEffect, useRef, useState } from 'react'
import { analyzeProviderEvidence, researchWeb } from '../services/api'
import { safeSourceUrl, submitResearch } from '../services/researchSubmission'

export default function WebResearch({onOpenConversation}) {
  const [query,setQuery]=useState('')
  const [credential,setCredential]=useState('')
  const [consent,setConsent]=useState(false)
  const [busy,setBusy]=useState(false)
  const [result,setResult]=useState(null)
  const [error,setError]=useState('')
  const submitting=useRef(false)
  const tracking=useRef(latestProviderRequest())
  const [analyze,setAnalyze]=useState(false),[aiConsent,setAIConsent]=useState(false)
  useEffect(()=>{tracking.current=latestProviderRequest();return()=>tracking.current.dispose()},[])
  async function submit(event) {
    event.preventDefault()
    if (submitting.current || !consent || !query.trim() || !credential || (analyze && !aiConsent)) return
    submitting.current=true
    const tracker=tracking.current,id=tracker.begin()
    setBusy(true); setResult(null); setError('')
    try {
      const result=await submitResearch({query,credential,consent,clearCredential:()=>setCredential(''),request:analyze?(q,key)=>analyzeProviderEvidence('tavily',{query:q,specialist:'sales',confirm_external_transmission:true,confirm_ai_transmission:true},key):researchWeb})
      if(tracker.current(id))setResult(result)
    } catch { if(tracker.current(id))setError('Web research could not be completed. Check access, configuration and provider availability.') }
    finally { submitting.current=false; if(tracker.current(id)){setBusy(false); setConsent(false);setAIConsent(false)} }
  }
  return <div className="mt-6 border-t border-slate-700 pt-5">
    <h3 className="font-semibold">Web research</h3>
    <p className="mt-2 text-sm text-slate-400">External sources are untrusted evidence. Review their accuracy and authority before use. Official-source preference is not guaranteed.</p>
    <form onSubmit={submit} className="mt-3 space-y-3">
      <input required disabled={busy} aria-label="Research query" maxLength={400} value={query} onChange={e=>{setQuery(e.target.value);setConsent(false);setAIConsent(false);setResult(null);setError('')}} placeholder="Research query" className="w-full rounded bg-slate-900 p-3"/>
      <input required disabled={busy} aria-label="Tavily API key" type="password" autoComplete="off" maxLength={512} value={credential} onChange={e=>{setCredential(e.target.value);setConsent(false);setAIConsent(false);setResult(null);setError('')}} placeholder="Tavily key for this request" className="w-full rounded bg-slate-900 p-3"/>
      <label className="flex gap-2 text-sm"><input disabled={busy} type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/>I consent to sending this query and API key to Tavily.</label>
      <label className="flex gap-2 text-sm"><input type="checkbox" disabled={busy} checked={analyze} onChange={e=>{setAnalyze(e.target.checked);setAIConsent(false);setResult(null)}}/>Prepare Sales evidence review</label>
      {analyze && <label className="flex gap-2 text-sm"><input type="checkbox" disabled={busy} checked={aiConsent} onChange={e=>setAIConsent(e.target.checked)}/>I separately consent to sending this query and returned sources to Gemini and saving this review.</label>}
      <button disabled={busy || !consent || !query.trim() || !credential || (analyze && !aiConsent)} className="rounded bg-blue-600 px-4 py-2 disabled:opacity-50">{busy?'Researching…':'Search web'}</button>
    </form>
    {busy && <p role="status">Searching external sources…</p>}
    {error && <p role="alert" className="mt-3 text-rose-300">{error}</p>}
    {result && <div className="mt-4 space-y-3" aria-live="polite"><p className="text-sm">Tavily research · untrusted evidence</p>{(result.evidence || result).sources?.length ? (result.evidence || result).sources.map((source,index)=>{
      const href=safeSourceUrl(source.url)
      return <article key={index} className="rounded bg-slate-900 p-3"><h4>{href ? <a href={href} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" className="text-blue-300 underline">{source.title}</a> : source.title}</h4><p className="mt-2 whitespace-pre-wrap text-sm text-slate-300">{source.excerpt}</p></article>
    }) : <p>No sources returned.</p>}</div>}
    {result?.task_id && <ProviderEvidenceReview result={result} onOpenConversation={onOpenConversation}/>}
  </div>
}
