import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import React from 'react'
import {renderToStaticMarkup} from 'react-dom/server'
import {createServer} from 'vite'
import {focusViewStart} from '../src/services/navigation.js'
import {readinessPresentation,taskDistribution,humanLabel} from '../src/services/presentation.js'

test('view navigation resets only the outer viewport and focuses without browser scrolling',()=>{
 const calls=[],transcript={scrollTop:487},history={scrollTop:193}
 focusViewStart({scrollTo:options=>calls.push(['scroll',options])},{focus:options=>calls.push(['focus',options])})
 assert.deepEqual(calls,[['focus',{preventScroll:true}],['scroll',{top:0,left:0,behavior:'instant'}]])
 assert.equal(transcript.scrollTop,487);assert.equal(history.scrollTop,193)
 focusViewStart({scrollTo:()=>{}},null)
})
test('navigation layout resets on view changes and opts out of retained browser offsets',async()=>{
 const source=await readFile('src/components/ApplicationShell.jsx','utf8')
 assert.match(source,/useLayoutEffect\(\(\)=>\{focusViewStart\(window,document.getElementById\('page-content'\)\)\},\[view\]\)/)
 assert.match(source,/scrollRestoration='manual'/);assert.match(source,/scrollRestoration=previous/)
 assert.match(source,/if\(next===view\)focusViewStart/)
 assert.doesNotMatch(source,/scrollIntoView/)
 const css=await readFile('src/index.css','utf8')
 assert.match(css,/scroll-margin-top:calc\(var\(--ax-header-height\) \+ 16px\)/)
 assert.match(css,/scrollbar-color:#43526b #0c131f/)
 assert.match(css,/overscroll-behavior:contain/)
})
test('missing worker presence does not turn verified database connectivity into a failure',()=>{
 const baseline={status:'not_ready',database:'connected',checkpoints:'compatible',worker_connection:'not_observed',providers:'not_probed'}
 const status=readinessPresentation(baseline)
 assert.equal(status.state,'attention');assert.equal(status.label,'Worker connection not observed')
 assert.match(status.message,/not a backend or database failure/)
 assert.equal(readinessPresentation({...baseline,database:'unavailable'}).state,'error')
 assert.equal(readinessPresentation({...baseline,checkpoints:'missing'}).label,'Checkpoint attention required')
 assert.equal(readinessPresentation({...baseline,checkpoints:'incompatible'}).state,'error')
 assert.equal(readinessPresentation({...baseline,worker_connection:'unknown'}).state,'attention')
 assert.equal(readinessPresentation({...baseline,status:'ready',worker_connection:'connection_observed'}).state,'connected')
 assert.match(readinessPresentation({...baseline,status:'ready',checkpoints:'not_required',worker_connection:'not_required'}).message,/not required/)
 assert.equal(readinessPresentation(null).state,'error')
})
test('task charts count every loaded status without rewriting historical failures or assuming success',()=>{
 const tasks=['completed','failed','failed','interrupted','cancelled','running','review_required',null].map(status=>({status}))
 const original=JSON.stringify(tasks),rows=taskDistribution(tasks)
 assert.equal(rows.reduce((n,x)=>n+x.count,0),tasks.length)
 assert.equal(rows.find(x=>x.status==='failed').count,2)
 assert.equal(rows.find(x=>x.status==='unknown').count,1)
 assert.equal(JSON.stringify(tasks),original);assert.deepEqual(taskDistribution([]),[])
 assert.equal(humanLabel('update_crm_lead'),'Update CRM Lead')
})
test('refined components separate configuration, observations and loaded evidence safely',async()=>{
 const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
 try{
  const {default:Dependencies}=await server.ssrLoadModule('/src/components/DependencyStatus.jsx')
  const html=renderToStaticMarkup(React.createElement(Dependencies,{readiness:{state:'attention',observation:{database:'connected',checkpoints:'compatible',worker_connection:'not_observed',providers:'not_probed'}}}))
  for(const label of ['Connectivity verified by SELECT 1','Compatible checkpoint version','Worker connection not observed','Not probed','current flags are not exposed'])assert.ok(html.includes(label),label)
  assert.match(html,/disabled gate is a restriction, not an outage/)
  const {default:Agent}=await server.ssrLoadModule('/src/components/AgentCard.jsx')
  for(const type of ['supervisor','sales','support']){
   const html=renderToStaticMarkup(React.createElement(Agent,{agent:{id:'owned-agent',agent_type:type,name:'<script>unsafe</script>',status:'active',description:'Synthetic fixture'},tasks:[{agent_id:'owned-agent',result:{tools:[{tool_name:'update_crm_lead'}]}}]}))
   assert.match(html,/Configured status/);assert.match(html,/Runtime availability: not probed/);assert.match(html,/Update CRM Lead/);assert.match(html,/update_crm_lead/);assert.match(html,/Technical identifier/);assert.doesNotMatch(html,/<script>/)
  }
  const {default:Distribution}=await server.ssrLoadModule('/src/components/TaskDistribution.jsx')
  const chart=renderToStaticMarkup(React.createElement(Distribution,{tasks:[{status:'failed'},{status:'completed'}]}))
  assert.match(chart,/Failed: 1 of 2 loaded tasks/);assert.match(chart,/Historical task failures are not current system-health failures/)
  assert.match(renderToStaticMarkup(React.createElement(Distribution,{tasks:[]})),/No task distribution yet/)
  assert.match(renderToStaticMarkup(React.createElement(Distribution,{tasks:[],error:true})),/distribution unavailable/)
 }finally{await server.close()}
})
test('Workspace has a single page heading, accessible composer and untruncated conversation titles',async()=>{
 const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
 try{
  const {default:Workspace}=await server.ssrLoadModule('/src/components/Workspace.jsx')
  const html=renderToStaticMarkup(React.createElement(Workspace))
  assert.doesNotMatch(html,/<h2[^>]*>AI Workspace<\/h2>/)
  assert.match(html,/>Conversations<\/h2>/);assert.match(html,/for="agentx-message"/);assert.match(html,/aria-describedby="composer-help"/)
  assert.match(html,/Shift\+Enter/);assert.match(html,/aria-label="Send message" disabled/)
  const source=await readFile('src/components/Workspace.jsx','utf8')
  assert.match(source,/title=\{c.title\}/);assert.match(source,/aria-label=\{c.title\+' · '\+c.id\}/)
  assert.match(source,/setDocumentConsent\(false\)/)
  const css=await readFile('src/index.css','utf8')
  assert.match(css,/\.ax-conversation-list strong \{white-space:normal/)
 }finally{await server.close()}
})
