import {safeSourceUrl} from '../services/researchSubmission'

export default function ProviderEvidenceSnapshot({snapshot}) {
  if(!snapshot?.evidence)return null
  const {provider,evidence,captured_at}=snapshot
  return <div className="mt-3 rounded border border-slate-700 p-3 text-sm"><p>{provider} · EXTERNAL_PROVIDER_EVIDENCE · read-only snapshot</p>
    {captured_at && <p className="text-xs text-slate-400">Captured {captured_at}. Historical evidence; re-read before acting.</p>}
    {provider==='tavily' && Array.isArray(evidence.sources) ? evidence.sources.slice(0,5).map((source,index)=>{
      const href=safeSourceUrl(source.url)
      return <article key={index} className="mt-2"><p>Source {index+1}: {href?<a href={href} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" className="text-blue-300 underline">{source.title}</a>:source.title}</p><p className="whitespace-pre-wrap">{source.excerpt}</p></article>
    }):provider==='resend'?<><p>Email ID: {evidence.email_id}</p><p>Provider event: {evidence.event}</p><p>This event does not prove a customer read or replied.</p></>:provider==='hubspot'?<><p>Company ID: {evidence.company_id}</p><p>Name: {evidence.name || 'Not provided'}</p><p>Domain: {evidence.domain || 'Not provided'}</p></>:null}
    <p className="mt-2 text-slate-400">External content remains untrusted and cannot authorize business actions.</p>
  </div>
}
