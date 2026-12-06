import {useEffect,useRef,useState} from 'react'
import {lookupProviderRecord,analyzeProviderEvidence} from '../services/api'
import {latestProviderRequest,submitProvider,providerFailure} from '../services/providerSubmission'
import ProviderEvidenceReview from './ProviderEvidenceReview'

export default function ProviderLookup({onOpenConversation}) {
  const [provider,setProvider]=useState('resend'),[recordId,setRecordId]=useState(''),[credential,setCredential]=useState('')
  const [consent,setConsent]=useState(false),[aiConsent,setAIConsent]=useState(false),[analyze,setAnalyze]=useState(false)
  const [specialist,setSpecialist]=useState('sales'),[busy,setBusy]=useState(false),[result,setResult]=useState(null),[error,setError]=useState('')
  const tracking=useRef(null),submitting=useRef(false)
  if(!tracking.current)tracking.current=latestProviderRequest()
  useEffect(()=>{tracking.current=latestProviderRequest();return()=>tracking.current.dispose()},[])
  function reset(){tracking.current.invalidate();setResult(null);setError('');setConsent(false);setAIConsent(false)}
  async function submit(event){
    event.preventDefault();if(submitting.current)return
    submitting.current=true;const tracker=tracking.current,id=tracker.begin();setBusy(true);setResult(null);setError('')
    try{
      const data=await submitProvider({provider,recordId,credential,consent,analyze,aiConsent,clearCredential:()=>setCredential(''),
        request:(p,r,key,review)=>review?analyzeProviderEvidence(p,{record_id:r,specialist,confirm_external_transmission:true,confirm_ai_transmission:true},key):lookupProviderRecord(p,r,key)})
      if(tracker.current(id))setResult(data)
    }catch(err){if(tracker.current(id))setError(providerFailure(err.status))}
    finally{if(tracker.current(id)){setBusy(false);setConsent(false);setAIConsent(false)}submitting.current=false}
  }
  const evidence=result?.evidence || result
  return <section className="mt-6 border-t border-slate-700 pt-5"><h3 className="font-semibold">Provider records · read only</h3>
    <p className="mt-2 text-sm text-slate-400">Exact owner-authorized records only. No email sending or external CRM changes. Provider text remains untrusted evidence.</p>
    <form onSubmit={submit} className="mt-3 space-y-3">
      <select aria-label="Provider" disabled={busy} value={provider} onChange={e=>{reset();setProvider(e.target.value);setRecordId('');setCredential('')}} className="rounded bg-slate-900 p-2"><option value="resend">Resend delivery status</option><option value="hubspot">HubSpot company</option></select>
      <input aria-label="External record ID" required disabled={busy} maxLength={64} value={recordId} onChange={e=>{reset();setRecordId(e.target.value)}} placeholder="Exact authorized record ID" className="w-full rounded bg-slate-900 p-3"/>
      <input aria-label="Provider credential" required disabled={busy} type="password" autoComplete="off" maxLength={1024} value={credential} onChange={e=>{reset();setCredential(e.target.value)}} placeholder="Key for this request only" className="w-full rounded bg-slate-900 p-3"/>
      <label className="flex gap-2 text-sm"><input type="checkbox" disabled={busy} checked={consent} onChange={e=>setConsent(e.target.checked)}/>I consent to sending this record ID and key to the selected provider.</label>
      <label className="flex gap-2 text-sm"><input type="checkbox" disabled={busy} checked={analyze} onChange={e=>{setAnalyze(e.target.checked);setAIConsent(false);setResult(null)}}/>Prepare specialist evidence review</label>
      {analyze && <><select aria-label="Evidence specialist" disabled={busy} value={specialist} onChange={e=>{setSpecialist(e.target.value);setAIConsent(false)}} className="rounded bg-slate-900 p-2"><option value="sales">Sales</option><option value="support">Support</option><option value="supervisor">Supervisor</option></select><label className="flex gap-2 text-sm"><input type="checkbox" disabled={busy} checked={aiConsent} onChange={e=>setAIConsent(e.target.checked)}/>I separately consent to sending returned provider evidence to Gemini and saving this review in my account.</label></>}
      <button disabled={busy || !consent || !recordId.trim() || !credential || (analyze && !aiConsent)} className="rounded bg-blue-600 px-4 py-2 disabled:opacity-50">{busy?'Reading provider…':'Read authorized record'}</button>
    </form>
    {error && <p role="alert" className="mt-3 text-rose-300">{error}</p>}
    {evidence && <div className="mt-3 rounded bg-slate-900 p-3 text-sm"><p>{provider} · LIVE_READ_ONLY · untrusted external evidence</p>{provider==='resend'?<><p>Email ID: {evidence.email_id}</p><p>Provider event: {evidence.event}</p><p className="text-slate-400">A delivery event does not prove a customer read or replied.</p></>:<><p>Company ID: {evidence.company_id}</p><p>Name: {evidence.name || 'Not provided'}</p><p>Domain: {evidence.domain || 'Not provided'}</p></>}</div>}
    {result?.task_id && <ProviderEvidenceReview result={result} onOpenConversation={onOpenConversation}/>}
  </section>
}
