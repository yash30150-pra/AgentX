import { Badge } from './ui/Primitives'
import { useEffect, useState } from 'react'
import Citation from "./Citation"
import { findTicketSources, createSandboxTicket, getSandboxTickets, proposeSandboxEscalation, proposeSandboxResolution } from '../services/api'

export default function SandboxTickets({refreshApprovals}) {
  const [items,setItems]=useState([]),[title,setTitle]=useState(''),[description,setDescription]=useState(''),[message,setMessage]=useState(''),[busy,setBusy]=useState(false)
  const [responses,setResponses]=useState({})
  const [sources,setSources]=useState({})
  async function findSources(ticket) {
    setBusy(true)
    try {
      const rows = await findTicketSources(ticket.id)
      setSources(previous => ({...previous,[ticket.id]: {rows}}))
    } catch (error) {
      setSources(previous => ({...previous,[ticket.id]: {error:error.message}}))
    } finally { setBusy(false) }
  }
  async function refresh(){ try { setItems(await getSandboxTickets()); setMessage('') } catch { setMessage('Sandbox support is disabled or unavailable.') } }
  useEffect(()=>{ refresh(); const timer=setInterval(refresh,5000); return ()=>clearInterval(timer) },[])
  async function create(e){ e.preventDefault(); setBusy(true); try { await createSandboxTicket(title,description); setTitle(''); setDescription(''); await refresh() } catch { setMessage('Ticket could not be created.') } finally { setBusy(false) } }
  async function escalate(ticket){ setBusy(true); try { await proposeSandboxEscalation(ticket.id); await refresh(); refreshApprovals(); setMessage('Escalation prepared for review in the Approval Center and workflow panel.') } catch { setMessage('Escalation could not be prepared.') } finally { setBusy(false) } }
  async function resolve(ticket){ setBusy(true); try { await proposeSandboxResolution(ticket.id,responses[ticket.id] || ''); await refresh(); refreshApprovals(); setMessage('Your response was prepared for separate approval; no customer was contacted.') } catch { setMessage('Resolution could not be prepared.') } finally { setBusy(false) } }
  return <section className="mt-8 rounded-2xl border border-slate-700/60 bg-[#111A2B] p-6"><h2 className="font-semibold">Customer support <span className="text-xs text-purple-300">SANDBOX</span></h2><p className="mt-2 text-sm text-slate-400">Tickets are isolated sandbox records. Escalation requests human review and does not contact a customer.</p><form onSubmit={create} className="mt-4 space-y-2"><input required maxLength={250} value={title} onChange={e=>setTitle(e.target.value)} placeholder="Ticket title" aria-label="Sandbox ticket title" className="w-full rounded border border-slate-700 bg-[#080D18] p-2"/><textarea required maxLength={10000} value={description} onChange={e=>setDescription(e.target.value)} placeholder="Describe the issue" aria-label="Sandbox ticket description" className="w-full rounded border border-slate-700 bg-[#080D18] p-2"/><button disabled={busy} className="rounded bg-blue-600 px-3 py-2 disabled:opacity-50">Create sandbox ticket</button></form>{message && <p role="status" className="mt-3 text-sm text-slate-400">{message}</p>}{!items.length && <p className="ax-muted">No tickets loaded. Create a synthetic ticket to begin.</p>}<div className="mt-3 space-y-3">{items.map(item=><article key={item.id} className="rounded-lg bg-slate-900/50 p-3 text-sm"><p>{item.title} <Badge value={item.status}/> ({item.priority})</p><p className="mt-2 text-slate-400">{item.description}</p>{item.status!=='resolved' && <div className="mt-3"><button type="button" disabled={busy} onClick={()=>findSources(item)} className="text-blue-400">Find policy sources (sends ticket description to Gemini)</button>{sources[item.id]?.error && <p role="status">{sources[item.id].error}</p>}{sources[item.id]?.rows && (sources[item.id].rows.length ? <ul aria-label="Policy sources for review">{sources[item.id].rows.map(source=><Citation key={source.document_id+':'+source.chunk_index} source={source}/>)}</ul> : <p>No matching policy sources.</p>)}</div>}{item.response && <p className="mt-2 text-slate-300">{item.response}</p>}{item.status==='open' && <button disabled={busy} onClick={()=>escalate(item)} className="mt-2 text-blue-400">Prepare escalation for approval</button>}{item.status!=='resolved' && <div className="mt-2 flex gap-2"><input aria-label="Human-written resolution" maxLength={10000} placeholder="Write a resolution for approval" value={responses[item.id] || ''} onChange={e=>setResponses({...responses,[item.id]:e.target.value})} className="min-w-0 flex-1 rounded border border-slate-700 bg-[#080D18] p-2"/><button disabled={busy || !responses[item.id]} onClick={()=>resolve(item)} className="text-blue-400 disabled:opacity-50">Propose resolution</button></div>}</article>)}</div></section>
}
