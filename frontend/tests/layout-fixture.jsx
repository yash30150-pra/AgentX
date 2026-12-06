// Synthetic, read-only rendering fixture: no auth, provider or application API imports.
import React,{useState} from 'react'
import {createRoot} from 'react-dom/client'
import ApplicationShell from '../src/components/ApplicationShell'
import ConversationHistory from '../src/components/ConversationHistory'
import {PageHeading} from '../src/components/ui/Primitives'
import {views} from '../src/services/navigation'
import '../src/index.css'
const longTitle='Analyze the available sandbox CRM leads and review support tickets to prepare a prioritized strategy. '.repeat(3)
const conversations=Array.from({length:20},(_,i)=>({id:(i+1).toString(16).padStart(8,'0')+'-0000-4000-8000-000000000000',title:i<2?longTitle:i===2?'UnbrokenTitle'.repeat(45):'Synthetic conversation '+(i+1)+' — '+longTitle}))
function Fixture(){
 const [selected,setSelected]=useState(conversations[0].id)
 return <ApplicationShell account={{email:'layout@example.test'}} onSignOut={()=>{}}>{({view,visited})=><>
  <div className="ax-scope" style={{marginBottom:12}}>SYNTHETIC LAYOUT TEST · No backend or provider requests</div>
  {views.filter(v=>visited.has(v)).map(v=><div key={v} hidden={view!==v}><PageHeading title={v==='workspace'?'AI Workspace':v}>Synthetic content, actual shell and history components.</PageHeading>{v==='workspace'?<section className="ax-workspace"><div className="ax-chat-grid"><aside className="ax-history"><h2>Conversations</h2><ConversationHistory conversations={conversations} conversationId={selected} onSelect={setSelected}/></aside><div className="ax-chat-main"><div className="ax-messages" style={{height:280}}>{Array.from({length:30},(_,i)=><p key={i} style={{padding:12}}>Synthetic saved transcript line {i+1}</p>)}</div><label htmlFor="fixture-message">Message input · synthetic only</label><textarea id="fixture-message" rows={3} style={{width:'100%'}}/><div style={{height:1200}}>Synthetic execution history spacing</div></div></div></section>:<div style={{height:1800}}>Synthetic scrollable page content</div>}</div>)}
 </>}</ApplicationShell>
}
createRoot(document.getElementById('root')).render(<Fixture/>)
