import test from 'node:test'
import assert from 'node:assert/strict'
import { restoreConversation, restorationError } from '../src/services/conversationRestoration.js'
const conversation='9a18501d-c3dc-474a-b221-3ecbdaef17b9',task='b2ab2783-c96e-432a-85d7-0d871a835fd1'

test('conversation and task IDs restore the same canonical conversation without generation',async()=>{
  for(const id of [conversation,task]) {
    let messagesId
    const result=await restoreConversation(id,{
      getConversation:async key=>{if(key===task)throw Object.assign(new Error(),{status:404});return {id:key,title:'Duplicate title'}},
      getTask:async key=>{assert.equal(key,task);return {id:task,conversation_id:conversation}},
      getMessages:async key=>{messagesId=key;return [{role:'assistant',content:'Saved result'}]},
    })
    assert.equal(result.conversation.id,conversation);assert.equal(messagesId,conversation)
    assert.equal(result.messages[0].content,'Saved result')
  }
})

test('authentication and owner failures never bypass access checks',async()=>{
  for(const status of [401,403,500]) {
    let fallback=false
    await assert.rejects(restoreConversation(conversation,{getConversation:async()=>{throw Object.assign(new Error('private detail'),{status})},getTask:async()=>{fallback=true}}))
    assert.equal(fallback,false)
    assert.ok(!restorationError({status}).includes('private'))
  }
  await assert.rejects(restoreConversation(task,{getConversation:async()=>{throw Object.assign(new Error(),{status:404})},getTask:async()=>{throw Object.assign(new Error(),{status:404})}}))
})

test('duplicate titles do not determine selection and invalid identifiers make no request',async()=>{
  const second='8a18501d-c3dc-474a-b221-3ecbdaef17b9'
  for(const id of [conversation,second]) {
    const result=await restoreConversation(id,{getConversation:async key=>({id:key,title:'Same title'}),getMessages:async key=>[{content:key}]})
    assert.equal(result.messages[0].content,id)
  }
  await assert.rejects(restoreConversation('Same title',{getConversation:()=>assert.fail('Invalid ID must be rejected')}))
})

test('knowledge evidence and safe provider failure survive restoration as saved metadata',async()=>{
  const saved=[{role:'assistant',content:'A source-supported policy.',metadata:{ordinary_chat:false,knowledge_status:'answered',sources:[{document_id:conversation,chunk_index:0}]}},
    {role:'assistant',content:'Document search could not be completed.',metadata:{ordinary_chat:false,knowledge_status:'error',sources:[]}}]
  const result=await restoreConversation(conversation,{getConversation:async()=>({id:conversation}),getMessages:async()=>saved})
  assert.deepEqual(result.messages,saved)
  assert.equal(result.messages[0].metadata.knowledge_status,'answered')
  assert.equal(result.messages[1].metadata.knowledge_status,'error')
})
