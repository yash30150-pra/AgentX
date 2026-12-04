import { useState } from 'react'
import { lookupProviderRecord } from '../services/api'

export default function ProviderLookup() {
  const [provider,setProvider]=useState('hubspot')
  const [record,setRecord]=useState('')
  const [credential,setCredential]=useState('')
  const [consent,setConsent]=useState(false)
  const [busy,setBusy]=useState(false)
  const [result,setResult]=useState(null)
  const [error,setError]=useState('')
  async function submit(event) {
    event.preventDefault()
    if (busy || !consent) return
    setBusy(true); setResult(null); setError('')
    const key=credential
    setCredential('')
    try { setResult(await lookupProviderRecord(provider,record,key)) }
    catch { setError('Lookup unavailable. Check the provider gate, assigned record permission and credential.') }
    finally { setBusy(false) }
  }
  return <section className="mt-8 rounded-2xl border border-slate-700/60 bg-[#111A2B] p-6">
    <h2 className="font-semibold">Provider record lookup</h2>
    <p className="mt-2 text-sm text-slate-400">Requires an administrator-assigned permission for your account and this external record.</p>
    <form onSubmit={submit} className="mt-4 space-y-3">
      <select aria-label="Provider" disabled={busy} value={provider} onChange={e=>{setProvider(e.target.value);setResult(null);setConsent(false)}} className="rounded bg-slate-900 p-2"><option value="hubspot">HubSpot company</option><option value="resend">Resend delivery status</option></select>
      <input required disabled={busy} aria-label="External record ID" value={record} onChange={e=>{setRecord(e.target.value);setResult(null)}} maxLength={64} placeholder="External record ID" className="block w-full rounded bg-slate-900 p-2"/>
      <input required disabled={busy} type="password" autoComplete="off" aria-label="Provider credential" value={credential} onChange={e=>setCredential(e.target.value)} maxLength={1024} placeholder="Provider credential for this request" className="block w-full rounded bg-slate-900 p-2"/>
      <label className="flex gap-2 text-sm"><input type="checkbox" checked={consent} disabled={busy} onChange={e=>setConsent(e.target.checked)}/>I authorize sending this record ID and credential to the selected provider.</label>
      <button disabled={busy || !consent} className="rounded bg-blue-600 px-4 py-2 disabled:opacity-50">{busy?'Looking up…':'Look up record'}</button>
    </form>
    {error && <p role="alert" className="mt-3 text-rose-300">{error}</p>}
    {result && <div role="status" className="mt-3 text-sm"><p>Live provider response</p>{provider==='hubspot' ? <><p>{result.name || 'Company name unavailable'}</p><p>{result.domain || 'Domain unavailable'}</p></> : <p>Delivery event — {result.event}</p>}</div>}
  </section>
}
