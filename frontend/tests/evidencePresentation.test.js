import test from 'node:test'
import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { taskProgress } from '../src/services/taskProgress.js'

test('completed, skipped, failed and review-only counts remain distinct',()=>{
  const statuses=['completed','skipped','failed','review_only']
  const task={result:{planning:{steps:statuses.map((status,index)=>({step_id:String(index)}))},tools:statuses.map((status,index)=>({step_id:String(index),status}))}}
  assert.deepEqual(taskProgress(task).counts,{completed:1,skipped:1,failed:1,review_only:1})
  assert.equal(taskProgress(task).processed,4)
})

test('safe Markdown renders formatting without executable HTML, images or unsafe links',async()=>{
  const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
  try {
    const {default:SafeMarkdown}=await server.ssrLoadModule('/src/components/SafeMarkdown.jsx')
    const html=renderToStaticMarkup(React.createElement(SafeMarkdown,{text:'# Strategy\n**Priority**\n- Review lead\n\n| Lead | Action |\n| --- | --- |\n| Fixture | Follow up |\n\n<script>alert(1)</script>\n[Unsafe](javascript:alert(1))\n[Safe](https://example.test/policy)\n![Image](https://example.test/tracker)\n```\n<img src=x onerror=alert(1)>\n```'}))
    assert.match(html,/<h3/);assert.match(html,/<strong>Priority<\/strong>/);assert.match(html,/<li>Review lead/);assert.match(html,/<table/)
    assert.match(html,/&lt;script&gt;/);assert.match(html,/<pre/)
    assert.doesNotMatch(html,/<script|<img|href="javascript:/)
    assert.match(html,/rel="noopener noreferrer"/)
    const {TaskProgressRow}=await server.ssrLoadModule('/src/components/TaskProgress.jsx')
    const task={id:'fixture',title:'Task',status:'completed',result:{response:'Final answer once',planning:{steps:[{step_id:'classify',agent:'support',description:'Classify'}]},tools:[{step_id:'classify',status:'skipped',skip_reason:'required_records_absent',output:{}}]}}
    const row=renderToStaticMarkup(React.createElement(TaskProgressRow,{task,action:null,showFinal:false}))
    assert.doesNotMatch(row,/Final answer once/)
    assert.match(row,/required records absent/);assert.match(row,/0 completed · 1 skipped/)
    const fallback=renderToStaticMarkup(React.createElement(TaskProgressRow,{task,action:null,showFinal:true}))
    assert.match(fallback,/Final answer once/)
  } finally {await server.close()}
})
