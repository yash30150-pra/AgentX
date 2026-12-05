import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { submitResearch, safeSourceUrl } from '../src/services/researchSubmission.js'

test('consent is required and credentials clear before request on success or failure', async () => {
  let cleared=false, calls=0
  const input={query:' synthetic query ',credential:'synthetic-key',consent:false,
    clearCredential:()=>{cleared=true},request:async()=>{calls++}}
  await assert.rejects(submitResearch(input))
  assert.equal(calls,0); assert.equal(cleared,false)
  input.consent=true
  input.request=async(query,key)=>{
    assert.equal(cleared,true); assert.equal(query,'synthetic query'); assert.equal(key,'synthetic-key')
    calls++; return {sources:[]}
  }
  assert.deepEqual(await submitResearch(input),{sources:[]})
  cleared=false
  input.request=async()=>{assert.equal(cleared,true); throw new Error('provider failure')}
  await assert.rejects(submitResearch(input))
})

test('source links reject executable schemes and embedded credentials', () => {
  for (const value of ['javascript:alert(1)','data:text/html,test','https://secret@example.test/','invalid']) {
    assert.equal(safeSourceUrl(value),null)
  }
  assert.equal(safeSourceUrl('https://example.test/policy'),'https://example.test/policy')
})

test('interface renders masked empty credentials, consent and initially disabled submit', async () => {
  const server=await createServer({server:{middlewareMode:true},appType:'custom'})
  let html
  try {
    const {default:WebResearch}=await server.ssrLoadModule('/src/components/WebResearch.jsx')
    html=renderToStaticMarkup(React.createElement(WebResearch))
  } finally { await server.close() }
  assert.match(html,/type="password"/)
  assert.match(html,/autoComplete="off"/)
  assert.match(html,/I consent to sending this query and API key to Tavily/)
  assert.match(html,/<button disabled=""/)
  assert.match(html,/untrusted evidence/)
  assert.doesNotMatch(html,/synthetic-key/)
})
