import test from 'node:test'
import assert from 'node:assert/strict'
import {createServer} from 'vite'
import React from 'react'
import {renderToStaticMarkup} from 'react-dom/server'

test('terminal or uncertain workflows never offer an execution shortcut',async()=>{
  const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
  try{
    const {resumableWorkflow}=await server.ssrLoadModule('/src/components/SandboxWorkflows.jsx')
    for(const status of ['completed','failed','expired','rejected','cancelled','review_required','processing','awaiting_approval'])
      assert.equal(resumableWorkflow({approval_status:'approved',status}),false)
    assert.equal(resumableWorkflow({approval_status:'approved',status:'queued'}),true)
    assert.equal(resumableWorkflow({approval_status:'pending',status:'awaiting_approval'}),false)
    const {default:Card}=await server.ssrLoadModule('/src/components/PendingCard.jsx')
    const html=renderToStaticMarkup(React.createElement(Card,{title:'Provider',description:'No live probe performed.',icon:()=>null}))
    assert.match(html,/Availability not monitored/);assert.doesNotMatch(html,/Pending integration/)
  }finally{await server.close()}
})
