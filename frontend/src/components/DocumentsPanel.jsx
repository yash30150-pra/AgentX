import { Badge } from './ui/Primitives'
import { useCallback, useEffect, useRef, useState } from 'react'
import { deleteDocument, getDocuments, processDocument, uploadDocument } from '../services/api'

export function processingMessage(code) {
  return ({storage_download_failed:'Storage unavailable. Retry when service recovers.',embedding_generation_failed:'Embedding provider unavailable. Check access and retry when eligible.',text_extraction_failed:'Unreadable, malformed or encrypted file. Upload a corrected document.',no_meaningful_chunks:'No extractable text. Upload a text-based document; OCR is unavailable.',document_source_invalid:'Stored file integrity check failed. Upload the source again.',storage_cleanup_failed:'Storage cleanup failed. This document is excluded from retrieval; retry deletion when service recovers.'})[code] || 'Processing failed. Review the document and retry eligibility.'
}

export function canProcess(document) {
  if (document.status === 'queued') return true
  if (document.status === 'failed') return document.processing_retryable !== false && (!document.processing_next_retry_at || Date.parse(document.processing_next_retry_at) <= Date.now())
  return document.status === 'processing' && document.processing_lease_expires_at && Date.parse(document.processing_lease_expires_at) < Date.now()
}

export function canDelete(document, now=Date.now()) {
  return document.status !== 'processing' || Boolean(document.processing_lease_expires_at && Date.parse(document.processing_lease_expires_at) < now)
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
    if (! /\.(pdf|docx|txt|csv|xlsx)$/i.test(file.name)) { setError('Choose PDF, DOCX, UTF-8 TXT/CSV or XLSX.'); return }
    await perform('upload', () => uploadDocument(file))
  }
  function remove(document) {
    if (window.confirm(`Delete ${document.original_filename}?`)) perform(document.id, () => deleteDocument(document.id))
  }
  return <section className="mt-8 rounded-2xl border border-slate-700/60 bg-[#111A2B] p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="font-semibold">Documents</h2><p className="mt-1 text-sm text-slate-400">Upload PDF, DOCX, TXT, CSV or XLSX and track processing. Deletion requires server-side enablement.</p></div><button type="button" onClick={refresh} className="text-sm text-blue-400">Refresh</button></div><form onSubmit={upload} className="mt-4 flex flex-wrap items-center gap-3"><input aria-label="Business document" type="file" accept=".pdf,.docx,.txt,.csv,.xlsx" onChange={e=>setFile(e.target.files?.[0] || null)} className="max-w-full text-sm"/><button disabled={!!busy || !file} className="rounded-lg bg-blue-600 px-3 py-2 text-sm disabled:opacity-50">{busy === 'upload' ? 'Uploading…' : 'Upload'}</button></form>{error && <p role="alert" className="mt-3 text-sm text-rose-300">{error}</p>}{loading ? <p className="mt-4 text-sm text-slate-400">Loading documents…</p> : !documents.length ? <p className="mt-4 text-sm text-slate-400">No documents uploaded yet.</p> : <div className="mt-4 space-y-3">{documents.map(document=><div key={document.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-900/50 p-3"><div><p className="break-all text-sm font-medium">{document.original_filename}</p><p className="mt-1 text-xs text-slate-400"><Badge value={document.status}/> · {document.size_bytes} bytes{document.error_code ? ' · '+processingMessage(document.error_code) : ''}</p></div><div className="flex gap-3 text-sm">{canProcess(document) && <button type="button" disabled={!!busy} onClick={()=>perform(document.id,()=>processDocument(document.id))} className="text-blue-400 disabled:opacity-50">{busy===document.id ? 'Working…' : document.status==='queued' ? 'Process' : 'Retry'}</button>}<button type="button" disabled={!!busy || !canDelete(document)} onClick={()=>remove(document)} className="text-rose-300 disabled:opacity-50">{document.status==='deleting' ? 'Retry deletion' : 'Delete'}</button></div></div>)}</div>}</section>
}
