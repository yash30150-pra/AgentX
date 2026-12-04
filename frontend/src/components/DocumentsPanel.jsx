import { useCallback, useEffect, useRef, useState } from 'react'
import { deleteDocument, getDocuments, processDocument, uploadDocument } from '../services/api'

function canProcess(document) {
  if (document.status === 'queued') return true
  if (document.status === 'failed') return document.processing_retryable !== false && (!document.processing_next_retry_at || Date.parse(document.processing_next_retry_at) <= Date.now())
  return document.status === 'processing' && document.processing_lease_expires_at && Date.parse(document.processing_lease_expires_at) < Date.now()
}

export default function DocumentsPanel() {
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [file, setFile] = useState(null)
  const alive = useRef(false)
  const refresh = useCallback(async () => {
    try {
      const rows = await getDocuments()
      if (alive.current) { setDocuments(rows); setError('') }
    } catch { if (alive.current) setError('Unable to load documents. Check your session and try again.') }
    finally { if (alive.current) setLoading(false) }
  }, [])
  useEffect(() => {
    alive.current = true; refresh()
    const timer = setInterval(refresh, 15000)
    return () => { alive.current = false; clearInterval(timer) }
  }, [refresh])
  async function perform(label, action) {
    setBusy(label); setError('')
    try { await action(); await refresh() }
    catch (err) { if (alive.current) setError(err instanceof Error ? err.message : 'The document action could not be completed.') }
    finally { if (alive.current) setBusy('') }
  }
  async function upload(event) {
    event.preventDefault()
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.pdf')) { setError('Only PDF uploads are currently supported.'); return }
    await perform('upload', () => uploadDocument(file))
  }
  function remove(document) {
    if (window.confirm(`Delete ${document.original_filename}?`)) perform(document.id, () => deleteDocument(document.id))
  }
  return <section className="mt-8 rounded-2xl border border-slate-700/60 bg-[#111A2B] p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="font-semibold">Documents</h2><p className="mt-1 text-sm text-slate-400">Upload PDFs and track processing. Deletion requires server-side enablement.</p></div><button type="button" onClick={refresh} className="text-sm text-blue-400">Refresh</button></div><form onSubmit={upload} className="mt-4 flex flex-wrap items-center gap-3"><input aria-label="PDF document" type="file" accept=".pdf,application/pdf" onChange={e=>setFile(e.target.files?.[0] || null)} className="max-w-full text-sm"/><button disabled={!!busy || !file} className="rounded-lg bg-blue-600 px-3 py-2 text-sm disabled:opacity-50">{busy === 'upload' ? 'Uploading…' : 'Upload'}</button></form>{error && <p role="alert" className="mt-3 text-sm text-rose-300">{error}</p>}{loading ? <p className="mt-4 text-sm text-slate-400">Loading documents…</p> : !documents.length ? <p className="mt-4 text-sm text-slate-400">No documents uploaded yet.</p> : <div className="mt-4 space-y-3">{documents.map(document=><div key={document.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-900/50 p-3"><div><p className="break-all text-sm font-medium">{document.original_filename}</p><p className="mt-1 text-xs text-slate-400">{document.status} · {document.size_bytes} bytes{document.error_code ? ' · Processing failed' : ''}</p></div><div className="flex gap-3 text-sm">{canProcess(document) && <button type="button" disabled={!!busy} onClick={()=>perform(document.id,()=>processDocument(document.id))} className="text-blue-400 disabled:opacity-50">{busy===document.id ? 'Working…' : document.status==='queued' ? 'Process' : 'Retry'}</button>}<button type="button" disabled={!!busy || document.status==='processing'} onClick={()=>remove(document)} className="text-rose-300 disabled:opacity-50">{document.status==='deleting' ? 'Retry deletion' : 'Delete'}</button></div></div>)}</div>}</section>
}
