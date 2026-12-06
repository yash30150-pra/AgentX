import test from 'node:test'
import assert from 'node:assert/strict'
import React from 'react'
import {renderToStaticMarkup} from 'react-dom/server'
import {createServer} from 'vite'
import {readFile} from 'node:fs/promises'

test('long duplicate conversation titles have independent IDs, selection and accessible complete-title disclosures',async()=>{
 const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
 try{
  const {default:History}=await server.ssrLoadModule('/src/components/ConversationHistory.jsx')
  const title='Repeated long title <script>unsafe</script> '.repeat(12)
  const html=renderToStaticMarkup(React.createElement(History,{conversations:[{id:'first-id-full-uuid',title},{id:'second-id-full-uuid',title}],conversationId:'second-id-full-uuid',onSelect:()=>{}}))
  assert.equal((html.match(/role="listitem"/g)||[]).length,2)
  assert.equal((html.match(/class="ax-conversation-title"/g)||[]).length,2)
  assert.equal((html.match(/class="ax-conversation-id"/g)||[]).length,2)
  assert.equal((html.match(/<summary>Full title and ID<\/summary>/g)||[]).length,2)
  assert.equal((html.match(/aria-current="true"/g)||[]).length,1)
  assert.match(html,/<code>first-id-full-uuid<\/code>/);assert.match(html,/<code>second-id-full-uuid<\/code>/)
  assert.doesNotMatch(html,/<script>/)
  assert.match(html,/aria-label="Repeated long title/)
 }finally{await server.close()}
})
test('history rows cannot shrink around overflowing text; main and header have separate grid rows',async()=>{
 const css=await readFile('src/index.css','utf8')
 assert.match(css,/\.ax-conversation-entry \{flex:0 0 auto/)
 assert.match(css,/\.ax-conversation-title \{display:-webkit-box/)
 assert.match(css,/-webkit-line-clamp:2/);assert.match(css,/max-height:3.3em/)
 assert.match(css,/\.ax-conversation-id \{display:block/)
 assert.match(css,/grid-template-rows:auto minmax\(0,1fr\) auto/)
 assert.doesNotMatch(css,/position:sticky/)
 assert.match(css,/min-height:0;\s+overflow:auto/)
})
