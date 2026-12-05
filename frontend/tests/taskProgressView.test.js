import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'

test('persisted plan renders active, failed, skipped and terminal states accurately',async()=>{
  const server=await createServer({server:{middlewareMode:true},appType:'custom'})
  try {
    const {TaskProgressRow}=await server.ssrLoadModule('/src/components/TaskProgress.jsx')
    const base={id:'task-fixture',title:'Current task',status:'running',result:{execution_status:'running',active_step:'second',planning:{steps:[{step_id:'first',agent:'sales',description:'Lookup'},{step_id:'second',agent:'support',description:'Classify'},{step_id:'third',agent:'supervisor',description:'Review'}]},tools:[{step_id:'first',status:'completed'}]}}
    const render=task=>renderToStaticMarkup(React.createElement(TaskProgressRow,{task,action:null,reconcile:()=>{}}))
    const running=render(base)
    assert.match(running,/active step second/);assert.match(running,/1\/3 steps processed/)
    assert.match(running,/Classify — running/);assert.match(running,/Review — pending/)
    const failed=render({...base,status:'failed',result:{...base.result,execution_status:'failed',error:'Tool failed safely',tools:[...base.result.tools,{step_id:'second',status:'failed'}]}})
    assert.match(failed,/Classify — failed/);assert.match(failed,/Review — not_run/)
    assert.match(failed,/Tool failed safely/);assert.doesNotMatch(failed,/active step/)
    const interrupted=render({...base,status:'interrupted',result:{...base.result,execution_status:'interrupted',error:'Review saved evidence'}})
    assert.match(interrupted,/interrupted/);assert.doesNotMatch(interrupted,/Check interrupted execution/)
    const final=render({...base,status:'completed',result:{...base.result,execution_status:'completed',response:'Verified final result'}})
    assert.match(final,/Verified final result/)
  } finally {await server.close()}
})
