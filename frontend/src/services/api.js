import { supabase } from './supabase'
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'

async function authorizedFetch(path, options = {}) {
  if (!supabase) throw new Error('Authentication is not configured')
  const { data, error } = await supabase.auth.getSession()
  if (error || !data.session?.access_token) throw Object.assign(new Error('Please sign in again'),{status:401})
  return fetch(`${API_BASE_URL}${path}`, { ...options, headers: { ...options.headers, Authorization: `Bearer ${data.session.access_token}` } })
}

async function fetchJson(path) {
  const response = await authorizedFetch(path)
  if (!response.ok) {const error=new Error('Request unavailable');error.status=response.status;throw error}
  return response.json()
}

export async function researchWeb(query, credential) {
  const response = await authorizedFetch('/research/search', {
    method: 'POST', cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-AgentX-Tavily-Key': credential },
    body: JSON.stringify({ query, max_results: 3, confirm_external_transmission: true }),
  })
  if (!response.ok) throw new Error('Research unavailable')
  return response.json()
}

export async function lookupProviderRecord(provider, record_id, credential) {
  if (!['hubspot', 'resend'].includes(provider)) throw new Error('Unsupported provider')
  const response = await authorizedFetch(`/providers/${provider}/lookup`, {
    method: 'POST', cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-AgentX-Provider-Key': credential },
    body: JSON.stringify({ record_id, confirm_external_transmission: true }),
  })
  if (!response.ok) throw Object.assign(new Error('Provider lookup unavailable'),{status:response.status})
  return response.json()
}

export async function analyzeProviderEvidence(provider, body, credential) {
  if(!['tavily','hubspot','resend'].includes(provider))throw new Error('Unsupported provider')
  const response=await authorizedFetch(`/providers/${provider}/analyze`,{method:'POST',cache:'no-store',
    headers:{'Content-Type':'application/json',[provider==='tavily'?'X-AgentX-Tavily-Key':'X-AgentX-Provider-Key']:credential},body:JSON.stringify(body)})
  if(!response.ok)throw Object.assign(new Error('Provider evidence review unavailable'),{status:response.status})
  return response.json()
}

export const getApiHealth = () => fetch(`${API_BASE_URL}/health`,{signal:AbortSignal.timeout(10000)}).then(r => { if (!r.ok) throw new Error('Health check failed'); return r.json() })
export const getDatabaseHealth = () => fetch(`${API_BASE_URL}/health/database`,{signal:AbortSignal.timeout(10000)}).then(r => { if (!r.ok) throw new Error('Health check failed'); return r.json() })
export const getAgents = () => fetchJson('/agents')
export const getChunkSource = (id, index) => fetchJson(`/documents/${encodeURIComponent(id)}/chunks/${encodeURIComponent(index)}`)
export const getTasks = () => fetchJson('/agent/tasks')
export const getApprovals = () => fetchJson('/approvals')
export const getActivity = () => fetchJson('/activity')
export const getConversations = () => fetchJson('/conversations')
export const getConversationDetails = id => fetchJson(`/conversations/${encodeURIComponent(id)}`)
export const getTaskProgress = id => fetchJson(`/agent/tasks/${encodeURIComponent(id)}`)
export const getWorkspaceProposals = id => fetchJson(`/agent/tasks/${encodeURIComponent(id)}/proposals`)
export async function createWorkspaceProposal(id,payload,key) {
  const response=await authorizedFetch(`/agent/tasks/${encodeURIComponent(id)}/proposals`,{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':key},body:JSON.stringify(payload)})
  if(!response.ok)throw new Error('Proposal unavailable. Check evidence freshness, access and sandbox configuration.')
  return response.json()
}
export async function getConversationMessages(id) {
  const messages=[]
  for(let offset=0;offset<1000;offset+=100) {
    const page=await fetchJson(`/conversations/${encodeURIComponent(id)}/messages?limit=100&offset=${offset}`)
    messages.push(...page)
    if(page.length<100)return messages
  }
  throw new Error('Conversation exceeds the supported history window')
}
export async function createWorkspaceConversation(title) {
  const response=await authorizedFetch('/conversations',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:title.slice(0,250)})})
  if (!response.ok) throw new Error('Conversation unavailable')
  return response.json()
}
export async function getConversationTasks(id, signal) {
  const response=await authorizedFetch(`/agent/tasks?conversation_id=${encodeURIComponent(id)}&limit=20`,{signal:AbortSignal.any([signal,AbortSignal.timeout(10000)]),cache:'no-store'})
  if (!response.ok) throw new Error('Progress unavailable')
  return response.json()
}
export async function reconcileTask(id) {
  const response=await authorizedFetch(`/agent/tasks/${encodeURIComponent(id)}/reconcile`,{method:'POST'})
  if (!response.ok) throw new Error('Task is active, unavailable or requires manual review.')
  return response.json()
}
export const getDocuments = () => fetchJson('/documents?limit=100')
async function documentRequest(path, options) {
  const response = await authorizedFetch(path, options)
  if (!response.ok) {
    if (response.status === 401) throw new Error('Your session has expired. Please sign in again.')
    if (response.status === 403) throw new Error('You do not have permission for this action.')
    if (response.status === 409) throw new Error('The document is busy, cannot be retried, or is not ready for this action.')
    if (response.status === 413) throw new Error('The file exceeds the upload size limit.')
    if (response.status === 415 || response.status === 422 || response.status === 400) throw new Error('The document is unsupported or could not be processed.')
    if (response.status === 503) throw new Error('This document service is currently unavailable.')
    throw new Error('The document action could not be completed.')
  }
  return response.status === 204 ? null : response.json()
}
export function uploadDocument(file) {
  const body = new FormData(); body.append('file', file)
  return documentRequest('/documents', { method: 'POST', body })
}
export const processDocument = id => documentRequest(`/documents/${encodeURIComponent(id)}/process`, { method: 'POST' })
export const deleteDocument = id => documentRequest(`/documents/${encodeURIComponent(id)}`, { method: 'DELETE' })
export async function sendChat(message, conversation_id, use_knowledge = false, planWithGemini = false) {
  const response = await authorizedFetch('/agent/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message, conversation_id, use_knowledge, plan_with_gemini: planWithGemini }) })
  if (!response.ok) throw new Error(`Agent request failed (${response.status})`)
  return response.json()
}
export async function decideApproval(id, approved) {
  const storageKey = `agentx-approval:${id}`
  const key = sessionStorage.getItem(storageKey) || crypto.randomUUID()
  sessionStorage.setItem(storageKey, key)
  const response = await authorizedFetch(`/approvals/${id}/${approved ? 'approve' : 'reject'}`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key }, body: JSON.stringify({ rejection_reason: approved ? null : 'Rejected from dashboard' }) })
  if (!response.ok) throw new Error('Approval decision failed')
  const result = await response.json()
  sessionStorage.removeItem(storageKey)
  return result
}
export const getSandboxWorkflows = () => fetchJson('/sandbox/workflows')
export const getSandboxQueue = () => fetchJson('/sandbox/queue')
export const getSandboxCheckpointStatus = id => fetchJson(`/sandbox/workflows/${encodeURIComponent(id)}/checkpoint-status`)
export async function cancelMissingSandboxCheckpoint(id) {
  const r=await authorizedFetch(`/sandbox/workflows/${encodeURIComponent(id)}/cancel-missing-checkpoint`,{method:'POST'})
  if(!r.ok) throw new Error('Workflow requires manual review or its checkpoint is available.')
  return r.json()
}
export async function createSandboxWorkflow(objective, company, planning_mode = 'fixture', requestId) {
  const r = await authorizedFetch('/sandbox/workflows', { method:'POST', headers:{'Content-Type':'application/json', ...(requestId ? {'Idempotency-Key':requestId} : {})}, body:JSON.stringify({objective,company,planning_mode}) })
  if (!r.ok) throw new Error('Sandbox workflow is unavailable.')
  return r.json()
}
export async function resumeSandboxWorkflow(id) {
  const r = await authorizedFetch(`/sandbox/workflows/${encodeURIComponent(id)}/resume`, {method:'POST'})
  if (!r.ok) throw new Error('Sandbox workflow could not resume.')
  return r.json()
}
export async function reconcileSandboxWorkflow(id) {
  const response=await authorizedFetch(`/sandbox/workflows/${encodeURIComponent(id)}/reconcile`,{method:'POST'})
  if(!response.ok)throw new Error('Reconciliation requires review or execution is active.')
  return response.json()
}
export async function cancelSandboxWorkflow(id) {
  const r = await authorizedFetch(`/sandbox/workflows/${encodeURIComponent(id)}/cancel`, {method:'POST'})
  if (!r.ok) throw new Error('Sandbox workflow could not be cancelled.')
  return r.json()
}
export async function createSandboxEmailDraft(id, recipient, requestId) {
  const r = await authorizedFetch(`/sandbox/workflows/${encodeURIComponent(id)}/email-draft`, {method:'POST',headers:{'Content-Type':'application/json', ...(requestId ? {'Idempotency-Key':requestId} : {})},body:JSON.stringify({recipient})})
  if (!r.ok) throw new Error('Sandbox email draft could not be prepared.')
  return r.json()
}
export async function findTicketSources(id) {
  const result = await authorizedFetch(`/sandbox/tickets/${encodeURIComponent(id)}/sources`, { method: 'POST' })
  if (!result.ok) throw new Error(result.status === 503 ? 'Document knowledge is disabled or unavailable.' : 'Document search failed.')
  return result.json()
}

export const getSandboxTickets = () => fetchJson('/sandbox/tickets')
export async function createSandboxTicket(title, description) {
  const r=await authorizedFetch('/sandbox/tickets',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title,description})})
  if(!r.ok) throw new Error('Sandbox ticket could not be created.')
  return r.json()
}
export async function proposeSandboxEscalation(id) {
  const r=await authorizedFetch(`/sandbox/tickets/${encodeURIComponent(id)}/escalation`,{method:'POST'})
  if(!r.ok) throw new Error('Escalation could not be prepared.')
  return r.json()
}
export async function proposeSandboxResolution(id, response) {
  const r=await authorizedFetch(`/sandbox/tickets/${encodeURIComponent(id)}/resolution`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({response})})
  if(!r.ok) throw new Error('Resolution could not be prepared.')
  return r.json()
}
export async function proposeSandboxLeadUpdate(id, notes, requestId) {
  const r=await authorizedFetch(`/sandbox/leads/${encodeURIComponent(id)}/update-proposal`,{method:'POST',headers:{'Content-Type':'application/json', ...(requestId ? {'Idempotency-Key':requestId} : {})},body:JSON.stringify({notes})})
  if(!r.ok) throw new Error('Sandbox CRM update could not be prepared.')
  return r.json()
}

export async function getReadinessHealth() {
 const r=await fetch(`${API_BASE_URL}/health/readiness`,{signal:AbortSignal.timeout(10000)})
 if(r.status!==503 && !r.ok)throw new Error('Readiness unavailable')
 return r.json()
}

export const getSandboxLeads = (search='',offset=0) => fetchJson(`/sandbox/leads?limit=20&offset=${offset}&search=${encodeURIComponent(search)}`)
