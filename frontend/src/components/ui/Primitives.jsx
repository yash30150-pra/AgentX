import { useEffect, useState } from 'react'
import { Copy, Check, Inbox } from 'lucide-react'
export function Badge({value='unknown'}) { return <span className="ax-badge" data-state={value}>{String(value).replaceAll('_',' ')}</span> }
export function EmptyState({title,children}) { return <div className="ax-empty"><Inbox size={26}/><h3>{title}</h3><p>{children}</p></div> }
export function PageHeading({eyebrow='AGENTX / CONTROL CENTER',title,children,action}) { return <header className="ax-page-heading"><div><p className="ax-eyebrow">{eyebrow}</p><h1>{title}</h1><p>{children}</p></div>{action}</header> }
export function CopyButton({text}) {const [state,setState]=useState('Copy');useEffect(()=>setState('Copy'),[text]);async function copy(){try{await navigator.clipboard.writeText(text);setState('Copied')}catch{setState('Copy unavailable')}}return <button type="button" className="ax-copy" aria-label="Copy response" onClick={copy}>{state==='Copied'?<Check size={14}/>:<Copy size={14}/>}<span role="status">{state}</span></button>}
