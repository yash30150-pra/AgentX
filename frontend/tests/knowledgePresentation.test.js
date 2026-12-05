import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'

test('document interface supports five formats and citations retain multiple source locations',async()=>{
  const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
  try {
    const {default:Documents,processingMessage}=await server.ssrLoadModule('/src/components/DocumentsPanel.jsx')
    const html=renderToStaticMarkup(React.createElement(Documents))
    assert.match(html,/accept=".pdf,.docx,.txt,.csv,.xlsx"/)
    assert.match(processingMessage('text_extraction_failed'),/corrected document/)
    assert.doesNotMatch(processingMessage('private-provider-body'),/private-provider-body/)
    const {sourceLocations,default:Citation}=await server.ssrLoadModule('/src/components/Citation.jsx')
    assert.equal(sourceLocations({sources:[{page_number:1},{page_number:2}]}),'page 1 · page 2')
    assert.equal(sourceLocations({sources:[{sheet_name:'Policies',row_number:4}]}),'Policies, row 4')
    const citation=renderToStaticMarkup(React.createElement(Citation,{source:{document_id:'fixture',document_name:'<script>private</script>',chunk_index:0,source_metadata:{sources:[{paragraph_number:2}]}}}))
    assert.match(citation,/paragraph 2/);assert.doesNotMatch(citation,/<script>/)
  } finally {await server.close()}
})
