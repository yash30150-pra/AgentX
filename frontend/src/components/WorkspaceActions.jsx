import { useEffect,useRef,useState } from 'react'
import { createWorkspaceProposal,getWorkspaceProposals,decideApproval } from '../services/api'
import { createRequestKeys } from '../services/requestKeys'

export default function WorkspaceActions({task}) {
  const [action,setAction]=useState('update_lead'),[target,setTarget]=useState(''),[value,setValue]=useState(''),[rationale,setRationale]=useState(''),[confirmed,setConfirmed]=useState(false)
  const [rows,setRows]=useState([]),[message,setMessage]=useState(''),[busy,setBusy]=useState(false),[refresh,setRefresh]=useState(0)
  const submitting=useRef(false),keys=useRef(null)
  if(!keys.current)keys.current=createRequestKeys()
  const leadAction=['update_lead','prepare_email'].includes(action)
  const records=(task.result?.tools || []).filter(step=>step.status==='completed' && step.tool_name===(leadAction?'list_sandbox_leads':'list_open_support_tickets') && step.output?.mode==='SANDBOX').flatMap(step=>step.output.records || [])
  useEffect(()=>{
    let active=true,timer,count=0
    async function poll(){
      try {const result=await getWorkspaceProposals(task.id);if(!active)return;setRows(result);if(++count<100)timer=setTimeout(poll,3000);else setMessage('Automatic proposal refresh paused. Refresh proposals to continue.')}
      catch {if(active)setMessage('Sandbox proposals are disabled or unavailable. Refresh to retry.')}
    }
    poll();return ()=>{active=false;clearTimeout(timer)}
  },[task.id,refresh])
  function change(setter,next){setter(next);setConfirmed(false)}
  async function propose(event){
    event.preventDefault();if(submitting.current || !confirmed)return
    submitting.current=true;setBusy(true);setMessage('')
    const field={update_lead:'notes',prepare_email:'recipient',resolve_ticket:'resolution'}[action]
    const payload={action,target_id:target,rationale,confirm_proposal:true,...(field?{[field]:value}:{})}
    const slot=`workspace-proposal:${task.id}`
    try {await createWorkspaceProposal(task.id,payload,keys.current.keyFor(slot,payload));keys.current.clear(slot);setConfirmed(false);setValue('');setRationale('');setMessage('Proposal saved. Review its exact action below before approving.');setRefresh(value=>value+1)}
    catch(error){setMessage(error.message)}finally{submitting.current=false;setBusy(false)}
  }
  async function decide(row,approved){
    if(submitting.current)return
    submitting.current=true;setBusy(true);setMessage('')
    try {await decideApproval(row.approval_id,approved);setRefresh(value=>value+1);setMessage(approved?'Approved and queued for the sandbox worker. Execution is pending.':'Proposal rejected.')}
    catch {setMessage('Decision unavailable. Refresh the saved proposal before retrying.')}
    finally{submitting.current=false;setBusy(false)}
  }
  return <div className="mt-3 border-t border-slate-700 pt-3">
    <p className="text-slate-400">Sandbox actions require an explicit proposal and a separate approval. Email execution creates a simulated outbox entry.</p>
    <form onSubmit={propose} className="mt-3 space-y-2">
      <select aria-label="Proposed sandbox action" disabled={busy} value={action} onChange={e=>{change(setAction,e.target.value);setTarget('');setValue('')}} className="rounded bg-slate-950 p-2"><option value="update_lead">Update CRM notes</option><option value="prepare_email">Prepare sandbox outreach</option><option value="escalate_ticket">Escalate support ticket</option><option value="resolve_ticket">Resolve support ticket</option></select>
      <select required disabled={busy} aria-label="Evidence-backed target" value={target} onChange={e=>change(setTarget,e.target.value)} className="block w-full rounded bg-slate-950 p-2"><option value="">Select a retrieved record</option>{records.map(record=><option key={record.id} value={record.id}>{record.company || record.title} · {record.id}</option>)}</select>
      {!records.length && <p>No matching records were retrieved. Obtain current analysis before proposing an action.</p>}
      {action!=='escalate_ticket' && <textarea required disabled={busy} maxLength={action==='resolve_ticket'?10000:action==='prepare_email'?320:2000} aria-label="Exact proposed value" placeholder={action==='prepare_email'?'Sandbox recipient email':action==='update_lead'?'Exact replacement CRM notes':'Human-reviewed support resolution'} value={value} onChange={e=>change(setValue,e.target.value)} className="block w-full rounded bg-slate-950 p-2"/>}
      <textarea required disabled={busy} maxLength={1000} aria-label="Proposal rationale" placeholder="Explain the evidence and intended benefit" value={rationale} onChange={e=>change(setRationale,e.target.value)} className="block w-full rounded bg-slate-950 p-2"/>
      <label className="flex gap-2"><input type="checkbox" disabled={busy} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>I request this sandbox action proposal for the selected record.</label>
      <button disabled={busy || !confirmed || !target} className="rounded bg-blue-600 px-3 py-2 disabled:opacity-50">Prepare proposal for approval</button>
    </form>
    {message && <p role="status" className="mt-2">{message}</p>}
    <button onClick={()=>setRefresh(value=>value+1)} className="mt-3 text-blue-300">Refresh proposals</button>
    {rows.map(row=><article key={row.id} className="mt-3 rounded border border-slate-700 p-3">
      <p>{row.objective} — {row.status}</p><p>Approval — {row.approval_status}</p>
      <p>Rationale — {row.plan[0]?.proposal_context?.rationale}</p>
      <pre className="my-2 overflow-x-auto whitespace-pre-wrap break-words">{JSON.stringify(row.action,null,2)}</pre>
      {row.approval_status==='pending' && <><button disabled={busy} onClick={()=>decide(row,true)} className="mr-3 text-emerald-300">Approve exact sandbox action</button><button disabled={busy} onClick={()=>decide(row,false)} className="text-rose-300">Reject</button></>}
      {row.job && <p>Worker — {row.job.status} · attempts {row.job.attempts}{row.job.error_code && ` · ${row.job.error_code}`}</p>}
      {row.status==='completed' && row.plan.filter(step=>step.result?.verified===true).map(step=><pre key={step.id} className="mt-2 whitespace-pre-wrap break-words">{JSON.stringify(step.result,null,2)}</pre>)}
      {row.status==='completed' && row.outbox && <p>Verified simulated outbox — {row.outbox.id}</p>}
    </article>)}
  </div>
}
