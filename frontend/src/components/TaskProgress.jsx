import { useEffect, useState } from 'react'
import { getConversationTasks, reconcileTask } from '../services/api'
import { watchTaskProgress } from '../services/taskPolling'
import { taskProgress } from '../services/taskProgress'
import SafeMarkdown from './SafeMarkdown'
import WorkspaceActions from './WorkspaceActions'

export default function TaskProgress({conversationId,executing,presentedResponses=[]}) {
  const [tasks,setTasks]=useState([])
  const [error,setError]=useState('')
  const [loading,setLoading]=useState(false)
  const [refresh,setRefresh]=useState(0)
  const [action,setAction]=useState(null)
  useEffect(()=>{
    setTasks([]);setError('');setLoading(Boolean(conversationId))
    if(!conversationId)return
    return watchTaskProgress({load:signal=>getConversationTasks(conversationId,signal),onRows:rows=>{setTasks(rows);setError('')},onError:setError,onLoading:setLoading,executing})
  },[conversationId,executing,refresh])
  async function reconcile(id) {
    setAction(id);setError('')
    try { await reconcileTask(id);setRefresh(value=>value+1) }
    catch { setError('Execution is active, unavailable or requires manual review. No replay was requested.') }
    finally { setAction(null) }
  }
  if(!conversationId)return null
  return <div className="mt-4 space-y-3" aria-label="Persisted task progress">
    <div className="flex justify-between"><h3 className="font-semibold">Task progress</h3><button type="button" onClick={()=>setRefresh(value=>value+1)} className="text-blue-300">Refresh progress</button></div>
    {loading && <p role="status">Loading saved progress…</p>}
    {error && <p role="alert">{error}</p>}
    {!loading && !tasks.length && <p className="text-sm text-slate-400">Waiting for a persisted task.</p>}
    {tasks.map(task=><TaskProgressRow key={task.id} task={task} action={action} reconcile={reconcile} showFinal={!presentedResponses.includes(task.result?.response) && !executing}/>)}
  </div>
}

export function TaskProgressRow({task,action,reconcile,showFinal=true}) {
  const [actionsOpen,setActionsOpen]=useState(false)
  const state=task.result || {}, {plan,results,counts,processed}=taskProgress(task)
  return <article className="rounded bg-slate-900 p-3 text-sm">
    <p>{task.title} — {task.status}</p><p className="text-xs text-slate-400">Task {task.id}</p>
    <p role="status">{state.execution_status || task.status}{state.active_step && task.status==='running' ? ` · active step ${state.active_step}`:''}</p>
    {plan.length>0 && <><progress aria-label="Processed plan steps" max={plan.length} value={processed}/><span> {processed}/{plan.length} steps processed · {counts.completed} completed · {counts.skipped} skipped · {counts.failed} failed · {counts.review_only} review-only</span><ol className="list-decimal pl-5">{plan.map(step=>{
      const result=results.find(row=>row.step_id===step.step_id)
      const status=result?.status || (task.status==='running' && state.active_step===step.step_id?'running':task.status==='running'?'pending':'not_run')
      const mode=result?.output?.mode || (result?.tool_name==='search_leads'?'MOCK':null)
      return <li key={step.step_id}>{step.agent} · {step.description} — {status}{result?.skip_reason && <span> · {result.skip_reason.replaceAll('_',' ')}</span>}{mode && <span> · {mode==='MOCK'?'MOCK (simulated evidence)':mode}</span>}</li>
    })}</ol></>}
    {state.error && <p className="mt-2 whitespace-pre-wrap">{state.error}</p>}
    {!state.error && showFinal && state.response && <SafeMarkdown text={state.response}/>}
    {task.status==='completed' && results.some(step=>step.output?.mode==='SANDBOX' && step.output.records?.length) && <><button type="button" onClick={()=>setActionsOpen(value=>!value)} className="mt-3 text-blue-300">{actionsOpen?'Close sandbox proposals':'Propose a sandbox action from this evidence'}</button>{actionsOpen && <WorkspaceActions task={task}/>}</>}
    {task.status==='running' && <button type="button" disabled={action!==null} onClick={()=>reconcile(task.id)} className="mt-2 text-amber-300">Check interrupted execution</button>}
  </article>

}
