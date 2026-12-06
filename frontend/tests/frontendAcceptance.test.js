import test from 'node:test'
import assert from 'node:assert/strict'
import React from 'react'
import {renderToStaticMarkup} from 'react-dom/server'
import {createServer} from 'vite'
import {initialView,viewUrl,views,loadedMetrics} from '../src/services/navigation.js'

test('navigation preserves canonical conversation IDs and rejects unknown views',()=>{
 assert.equal(initialView('?view=knowledge','#conversation=owned-id'),'knowledge')
 assert.equal(initialView('','#conversation=owned-id'),'workspace')
 assert.equal(initialView('?view=untrusted',''),'overview')
 assert.equal(viewUrl('http://localhost:5173/?view=workspace#conversation=owned-id','approvals'),'/?view=approvals#conversation=owned-id')
 assert.equal(new URL(viewUrl('http://localhost/?view=workspace','javascript:invalid'),'http://localhost').searchParams.get('view'),'workspace')
 assert.equal(new Set(views).size,9)
})
test('loaded metrics distinguish completed, failed/review and pending without fabricating totals',()=>{
 assert.deepEqual(loadedMetrics([]),{completed:0,failed:0,pending:0})
 assert.deepEqual(loadedMetrics(['completed','failed','review_required','interrupted','running','awaiting_approval','cancelled','rejected','expired'].map(status=>({status}))),{completed:1,failed:3,pending:2})
})
test('all nine application destinations render with sandbox boundaries and accessible navigation',async()=>{
 const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
 const oldWindow=globalThis.window
 try{
  const {default:Dashboard}=await server.ssrLoadModule('/src/pages/Dashboard.jsx')
  for(const view of views){
   globalThis.window={location:{search:'?view='+view,hash:''}}
   const html=renderToStaticMarkup(React.createElement(Dashboard,{account:{email:'synthetic@example.test'},onSignOut:()=>{}}))
   assert.match(html,/Main navigation/);assert.match(html,/Skip to content/);assert.match(html,/aria-current="page"/);assert.match(html,/No live business mutations/)
   if(view==='overview'){assert.match(html,/Within loaded owner-scoped records/);assert.doesNotMatch(html,/\$[0-9]/)}
   if(view==='workspace'){assert.match(html,/Conversation history/);assert.match(html,/Message to AgentX/);assert.match(html,/type="password"/)}
   if(view==='crm'){assert.match(html,/Search sandbox companies/);assert.match(html,/20 records per page/)}
   if(view==='knowledge'){assert.match(html,/accept=".pdf,.docx,.txt,.csv,.xlsx"/);assert.match(html,/server-gated/)}
   if(view==='system')assert.match(html,/HubSpot live acceptance remains externally blocked/)
  }
 }finally{globalThis.window=oldWindow;await server.close()}
})
test('task table and badges render actual record statuses, escape content and support empty filters',async()=>{
 const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
 try{
  const {TaskTable}=await server.ssrLoadModule('/src/pages/Dashboard.jsx')
  const html=renderToStaticMarkup(React.createElement(TaskTable,{tasks:[{id:'fixture',title:'<script>unsafe</script>',status:'review_required'}]}))
  assert.doesNotMatch(html,/<script>/);assert.match(html,/data-state="review_required"/);assert.match(html,/fixture/)
  assert.match(renderToStaticMarkup(React.createElement(TaskTable,{tasks:[{id:'fixture',title:'Known',status:'completed'}],query:'absent'})),/No matching tasks/)
 }finally{await server.close()}
})
test('approval controls retain exact payload, task identity and separate outcome language',async()=>{
 const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
 try{
  const {default:Panel}=await server.ssrLoadModule('/src/components/ApprovalCenter.jsx')
  const html=renderToStaticMarkup(React.createElement(Panel,{loading:false,refresh:()=>{},approvals:[{id:'fixture-approval',task_id:'fixture-task',status:'pending',action_type:'sandbox_update',action_payload:{lead_id:'owned-id',notes:'<img src=x onerror=alert(1)>'}}]}))
  assert.match(html,/fixture-task/);assert.match(html,/owned-id/);assert.match(html,/Approve/);assert.match(html,/Reject/);assert.match(html,/Queue submission is not a verified outcome/);assert.doesNotMatch(html,/<img/)
 }finally{await server.close()}
})
test('new presentation primitives never interpret HTML and copy control advertises its actual action',async()=>{
 const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
 try{
  const {CopyButton,EmptyState}=await server.ssrLoadModule('/src/components/ui/Primitives.jsx')
  assert.match(renderToStaticMarkup(React.createElement(CopyButton,{text:'private fixture'})),/aria-label="Copy response"/)
  const html=renderToStaticMarkup(React.createElement(EmptyState,{title:'<script>unsafe</script>'},'No records'))
  assert.doesNotMatch(html,/<script>/);assert.match(html,/No records/)
 }finally{await server.close()}
})
