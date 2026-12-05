import { Fragment } from 'react'
import { safeSourceUrl } from '../services/researchSubmission'

function inline(text,depth=0) {
  if(depth>4)return text
  const pattern=/(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*|\[[^\]\n]+\]\([^\s)]+\))/g
  const parts=[];let offset=0
  for(const match of text.matchAll(pattern)) {
    parts.push(text.slice(offset,match.index))
    const token=match[0],key=match.index
    if(token.startsWith('`'))parts.push(<code key={key} className="rounded bg-slate-800 px-1">{token.slice(1,-1)}</code>)
    else if(token.startsWith('**'))parts.push(<strong key={key}>{inline(token.slice(2,-2),depth+1)}</strong>)
    else if(token.startsWith('*'))parts.push(<em key={key}>{inline(token.slice(1,-1),depth+1)}</em>)
    else {
      const split=token.indexOf(']('),label=token.slice(1,split),href=safeSourceUrl(token.slice(split+2,-1))
      parts.push(href?<a key={key} href={href} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" className="text-blue-300 underline">{label}</a>:<Fragment key={key}>{label}</Fragment>)
    }
    offset=match.index+token.length
  }
  parts.push(text.slice(offset));return parts
}

export default function SafeMarkdown({text=''}) {
  // Small presentation-only Markdown subset. All text stays in React nodes;
  // HTML, images and executable links have no rendering capability.
  const lines=String(text).split('\n'),blocks=[]
  for(let index=0;index<lines.length;index++) {
    const line=lines[index],key=index
    if(line.startsWith('```')) {
      const code=[]
      while(index+1<lines.length && !lines[index+1].startsWith('```'))code.push(lines[++index])
      if(index+1<lines.length)index++
      blocks.push(<pre key={key} className="my-2 overflow-x-auto rounded bg-slate-950 p-3"><code>{code.join('\n')}</code></pre>);continue
    }
    if(!line.trim())continue
    if(line.includes('|') && index+1<lines.length && /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(lines[index+1])) {
      const cells=value=>value.trim().replace(/^\|/,'').replace(/\|$/,'').split('|').map(cell=>cell.trim())
      const headings=cells(line),rows=[]
      index++
      while(index+1<lines.length && lines[index+1].includes('|') && cells(lines[index+1]).length===headings.length)rows.push(cells(lines[++index]))
      blocks.push(<div key={key} className="my-2 overflow-x-auto"><table className="w-full border-collapse text-left"><thead><tr>{headings.map((cell,column)=><th key={column} className="border border-slate-700 p-2">{inline(cell)}</th>)}</tr></thead><tbody>{rows.map((row,rowIndex)=><tr key={rowIndex}>{row.map((cell,column)=><td key={column} className="border border-slate-700 p-2">{inline(cell)}</td>)}</tr>)}</tbody></table></div>);continue
    }
    if(/^>\s?/.test(line)) {blocks.push(<blockquote key={key} className="my-2 border-l-2 border-blue-400 pl-3">{inline(line.replace(/^>\s?/,''))}</blockquote>);continue}
    const heading=/^(#{1,6})\s+(.+)$/.exec(line)
    if(heading) {const Heading=`h${Math.min(6,heading[1].length+2)}`;blocks.push(<Heading key={key} className="mt-3 font-semibold">{inline(heading[2])}</Heading>);continue}
    if(/^\s*(?:[-*]|\d+\.)\s+/.test(line)) {
      const numbered=/^\s*\d+\./.test(line),items=[]
      const marker=numbered?/^\s*\d+\.\s+/:/^\s*[-*]\s+/
      while(index<lines.length && marker.test(lines[index])) {items.push(<li key={index}>{inline(lines[index].replace(marker,''))}</li>);index++}
      index--;const List=numbered?'ol':'ul';blocks.push(<List key={key} className={`my-2 pl-5 ${numbered?'list-decimal':'list-disc'}`}>{items}</List>);continue
    }
    blocks.push(<p key={key} className="my-1 whitespace-pre-wrap">{inline(line)}</p>)
  }
  return <div className="break-words">{blocks}</div>
}
