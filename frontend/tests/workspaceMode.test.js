import test from 'node:test'
import assert from 'node:assert/strict'
import { workspaceRequestOptions } from '../src/services/workspaceMode.js'

test('document retrieval requires explicit consent and never enables planning', () => {
  assert.equal(workspaceRequestOptions('knowledge', false), null)
  assert.equal(workspaceRequestOptions('knowledge', undefined), null)
  assert.deepEqual(workspaceRequestOptions('knowledge', true), {useKnowledge:true,planWithGemini:false})
  assert.deepEqual(workspaceRequestOptions('plan', true), {useKnowledge:false,planWithGemini:true})
  assert.deepEqual(workspaceRequestOptions('chat', false), {useKnowledge:false,planWithGemini:false})
  assert.equal(workspaceRequestOptions('unknown', true), null)
})
