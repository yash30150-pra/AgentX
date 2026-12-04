import { useState } from 'react'
import { getChunkSource } from '../services/api'

export default function Citation({ source }) {
  const [content, setContent] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  async function toggle() {
    if (content !== null) { setContent(null); return }
    setBusy(true)
    setError(false)
    try {
      const result = await getChunkSource(source.document_id, source.chunk_index)
      setContent(result.content)
    } catch { setError(true) }
    finally { setBusy(false) }
  }
  return <li>
    <button type="button" disabled={busy} aria-expanded={content !== null} onClick={toggle} className="text-blue-300 underline">
      {source.document_name} · chunk {source.chunk_index}
      {source.source_metadata?.page_number && ` · page ${source.source_metadata.page_number}`}
    </button>
    {source.segment_indexes?.length > 0 && <span> · excerpts {source.segment_indexes.map(i => i + 1).join(', ')}</span>}
    {busy && <span role="status"> Loading source…</span>}
    {error && <span role="status"> Source unavailable.</span>}
    {content !== null && <blockquote className="my-2 whitespace-pre-wrap border-l-2 border-blue-500 pl-3">{content}</blockquote>}
  </li>
}
