import ProviderLookup from '../components/ProviderLookup'
import { Activity, Bot, BrainCircuit, Database, Network, UsersRound } from 'lucide-react'
import StatusCard from '../components/StatusCard'
import PendingCard from '../components/PendingCard'
import { useSystemHealth } from '../hooks/useSystemHealth'
import { useAgentData } from '../hooks/useAgentData'
import Workspace from '../components/Workspace'
import ApprovalCenter from '../components/ApprovalCenter'
import DocumentsPanel from '../components/DocumentsPanel'
import SandboxWorkflows from '../components/SandboxWorkflows'
import SandboxTickets from '../components/SandboxTickets'

export default function Dashboard() {
  const { api, database } = useSystemHealth()
  const data = useAgentData()
  return <main className="mx-auto max-w-7xl px-5 py-10 sm:px-8"><header className="mb-10 flex items-center gap-4"><div className="rounded-2xl bg-gradient-to-br from-blue-500 to-violet-600 p-3"><Bot/></div><div><p className="text-xs font-semibold uppercase tracking-[.25em] text-blue-400">Autonomous Revenue Teammate</p><h1 className="text-3xl font-bold tracking-tight">AgentX Overview</h1></div></header>
  <section className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3"><StatusCard title="Backend API" status={api} icon={Activity}/><StatusCard title="Database" status={database} icon={Database}/><PendingCard title="AI Engine" description="Gemini powers configured chat; live provider availability is not monitored here." icon={BrainCircuit}/><PendingCard title="Agent Orchestration" description="Supervisor routes sales and support requests; durable workflows remain in development." icon={Network}/><PendingCard title="CRM Workflow" description="CRM tools currently use simulated data; real integrations are not connected." icon={UsersRound}/><PendingCard title="Customer Support" description="Support tools are simulated; knowledge retrieval and ticket execution remain in development." icon={Bot}/></section>
  <section className="mt-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[['Agents loaded',data.agents.length],['Active agents loaded',data.agents.filter(x=>x.status==='active').length],['Tasks loaded',data.tasks.length],['Pending approvals loaded',data.approvals.filter(x=>x.status==='pending').length]].map(([label,value])=><div key={label} className="rounded-xl border border-slate-700/60 bg-[#111A2B] p-4"><p className="text-sm text-slate-400">{label}</p><p className="mt-2 text-2xl font-bold">{data.loading?'—':value}</p></div>)}</section>
  <section className="mt-8 rounded-2xl border border-slate-700/60 bg-[#111A2B] p-6"><div className="flex items-center gap-3"><Activity className="text-blue-400"/><h2 className="font-semibold">Recent agent activity</h2></div><p className="mt-3 text-sm text-slate-400">{data.error || (data.activity.length ? `${data.activity.length} logged tool executions.` : 'No tool executions yet.')}</p></section><ApprovalCenter approvals={data.approvals} loading={data.loading} refresh={data.refresh}/><SandboxWorkflows refreshApprovals={data.refresh}/><SandboxTickets refreshApprovals={data.refresh}/><DocumentsPanel/><Workspace/><ProviderLookup/></main>
}

