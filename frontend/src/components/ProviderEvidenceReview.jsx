export default function ProviderEvidenceReview({result,onOpenConversation}) {
  return <div className="mt-3 rounded border border-slate-700 p-3 text-sm">
    <p>{result.handled_by} specialist · {result.analysis_status} · EXTERNAL_PROVIDER_EVIDENCE</p>
    {result.captured_at && <p className="text-xs text-slate-400">Snapshot captured {result.captured_at}. Re-read the provider before making decisions.</p>}
    <p className="mt-2 text-slate-400">Extractive observations and review-only suggestions. External evidence does not authorize business actions.</p>
    {result.facts?.map((fact,i)=><blockquote key={i} className="mt-2 whitespace-pre-wrap border-l-2 border-cyan-500 pl-2">Source {fact.source_index+1}: {fact.quote}</blockquote>)}
    {result.review_only_next_steps?.map((step,i)=><p key={i} className="mt-2">{step}</p>)}
    {result.failure_code && <p role="status">No validated analysis was produced. Review the evidence or retry after checking service availability.</p>}
    {onOpenConversation && <button type="button" onClick={()=>onOpenConversation(result.conversation_id)} className="mt-3 text-blue-300 underline">Open saved evidence review</button>}
  </div>
}
