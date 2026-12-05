import { useState } from 'react'
import { getChunkSource } from '../services/api'

export function sourceLocations(metadata={}) {
  const sources=Array.isArray(metadata?.sources)?metadata.sources:[metadata || {}]
  return [...new Set(sources.filter(source=>source && typeof source==='object').map(source=>{
    const labels=[]
    if(Number.isInteger(source.page_number))labels.push(`page ${source.page_number}`)
    if(Number.isInteger(source.paragraph_number))labels.push(`paragraph ${source.paragraph_number}`)
    if(typeof source.sheet_name==='string')labels.push(source.sheet_name.slice(0,100))
    if(Number.isInteger(source.row_number))labels.push(`row ${source.row_number}`)
    if(Number.isInteger(source.character_start))labels.push(`character ${source.character_start}`)
    return labels.join(', ')
  }).filter(Boolean))].slice(0,6).join(' · ')
}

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
      {sourceLocations(source.source_metadata) && ` · ${sourceLocations(source.source_metadata)}`}
    </button>
    {source.segment_indexes?.length > 0 && <span> · excerpts {source.segment_indexes.map(i => i + 1).join(', ')}</span>}
    {busy && <span role="status"> Loading source…</span>}
    {error && <span role="status"> Source unavailable.</span>}
    {content !== null && <blockquote className="my-2 whitespace-pre-wrap border-l-2 border-blue-500 pl-3">{content}</blockquote>}
  </li>
}
