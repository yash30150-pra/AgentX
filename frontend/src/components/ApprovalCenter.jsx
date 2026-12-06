import { Badge } from './ui/Primitives'
import { useRef, useState } from 'react'
import { decideApproval } from '../services/api'
export default function ApprovalCenter({ approvals, loading, refresh }) {
 const pending=approvals.filter(x=>x.status==='pending')
 const inFlight=useRef(new Set())
 const [busy,setBusy]=useState({})
 const [showHistory,setShowHistory]=useState(false)
 const [message,setMessage]=useState('')
 async function decide(id,approved){
  if(inFlight.current.has(id)) return
  inFlight.current.add(id); setBusy(x=>({...x,[id]:true})); setMessage('')
  try { await decideApproval(id,approved); setMessage('Decision recorded. Check execution status for the outcome.') }
  catch { setMessage('Decision could not be confirmed. Refresh and check its status before trying again.') }
  finally {
   try { await refresh() } catch { setMessage('Could not refresh approval status. Check the connection before retrying.') }
   inFlight.current.delete(id); setBusy(x=>({...x,[id]:false}))
  }
 }
 return <section className="mt-8 rounded-2xl border border-slate-700/60 bg-[#111A2B] p-6"><div className="ax-panel-heading"><div><h2 className="font-semibold">Approval Center</h2><p className="ax-muted">Exact payload approval only. Queue submission is not a verified outcome.</p></div><Badge value="sandbox"/></div>{message && <p role="status" className="mt-3 text-sm text-slate-300">{message}</p>}{loading?<p className="mt-3 text-sm text-slate-500">Loading approvals…</p>:pending.length?<div className="mt-4 space-y-3">{pending.map(x=><div key={x.id} className="rounded-xl bg-slate-900/50 p-4"><div className="ax-panel-heading"><p className="text-sm font-medium">{x.action_type}</p><Badge value={x.status}/></div><small className="ax-record-id">Task {x.task_id} · Approval {x.id}</small><pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-words text-xs text-slate-400">{JSON.stringify(x.action_payload,null,2)}</pre><div className="mt-3 flex gap-2"><button disabled={busy[x.id]} onClick={()=>decide(x.id,true)} className="rounded-lg bg-emerald-600 px-3 py-1 text-sm disabled:opacity-50">Approve</button><button disabled={busy[x.id]} onClick={()=>decide(x.id,false)} className="rounded-lg bg-rose-700 px-3 py-1 text-sm disabled:opacity-50">Reject</button></div></div>)}</div>:<p className="mt-3 text-sm text-slate-500">No pending approvals.</p>}<button type="button" className="ax-text-button ax-history-toggle" onClick={()=>setShowHistory(!showHistory)}>{showHistory?'Hide':'Show'} loaded decision history</button>{showHistory && <div className="ax-decision-history">{approvals.filter(x=>x.status!=='pending').map(x=><article key={x.id}><strong>{x.action_type}</strong> <Badge value={x.status}/><small className="ax-record-id">{x.id}</small>{x.rejection_reason && <p>{x.rejection_reason}</p>}</article>)}{!approvals.some(x=>x.status!=='pending') && <p className="ax-muted">No decisions in loaded records.</p>}</div>}</section>
}
