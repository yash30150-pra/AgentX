import { CheckCircle2, CircleAlert, LoaderCircle } from 'lucide-react'

const stateStyles = { connected: 'text-emerald-400', disconnected: 'text-amber-400', attention: 'text-amber-300', error: 'text-rose-400', loading: 'text-blue-400' }
export default function StatusCard({ title, status, icon: Icon }) {
  const Indicator = status.state === 'connected' ? CheckCircle2 : status.state === 'loading' ? LoaderCircle : CircleAlert
  return <article className="rounded-2xl border border-slate-700/60 bg-[#111A2B] p-5 shadow-xl shadow-black/10">
    <div className="mb-5 flex items-center justify-between"><div className="rounded-xl bg-blue-500/10 p-3 text-blue-400"><Icon size={22}/></div><Indicator size={19} className={stateStyles[status.state]}/></div>
    <h2 className="text-base font-semibold">{title}</h2><p className={`mt-2 text-sm capitalize ${stateStyles[status.state]}`}>{status.label || status.state}</p><p className="mt-1 min-h-10 text-xs leading-5 text-slate-400">{status.message}</p>
  </article>
}
