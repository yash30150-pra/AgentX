import test from 'node:test'
import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

test('Workspace requires explicit proposal consent and keeps approval separate',async()=>{
  const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
  try {
    const {default:WorkspaceActions}=await server.ssrLoadModule('/src/components/WorkspaceActions.jsx')
    const task={id:'fixture',result:{tools:[{status:'completed',tool_name:'list_sandbox_leads',output:{mode:'SANDBOX',records:[{id:'lead-fixture',company:'Owned fixture'}]}}]}}
    const html=renderToStaticMarkup(React.createElement(WorkspaceActions,{task}))
    assert.match(html,/Owned fixture/)
    assert.match(html,/I request this sandbox action proposal/)
    assert.match(html,/button disabled=""/)
    assert.match(html,/separate approval/)
    assert.match(html,/simulated outbox/)
    assert.doesNotMatch(html,/Approve exact sandbox action/)
  } finally {await server.close()}
})
