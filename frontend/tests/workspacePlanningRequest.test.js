import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'

test('authenticated chat client transmits the selected Gemini planning option',async()=>{
  const originalFetch=globalThis.fetch
  const requests=[]
  const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom',plugins:[{
    name:'test-auth-session',enforce:'pre',load(id){
      if(id.replaceAll('\\','/').endsWith('/src/services/supabase.js')) return "export const supabase={auth:{getSession:async()=>({data:{session:{access_token:'synthetic-session'}}})}}"
    }
  }]})
  try {
    globalThis.fetch=async(url,options)=>{requests.push(options);return {ok:true,json:async()=>({status:'completed'})}}
    const {sendChat,createWorkspaceProposal}=await server.ssrLoadModule('/src/services/api.js')
    await sendChat('Read-only analysis','conversation-fixture',false,true)
    await sendChat('Ordinary chat','conversation-fixture',false,false)
    assert.equal(JSON.parse(requests[0].body).plan_with_gemini,true)
    assert.equal(JSON.parse(requests[1].body).plan_with_gemini,false)
    assert.equal(requests[0].headers.Authorization,'Bearer synthetic-session')
    assert.equal(JSON.parse(requests[0].body).use_knowledge,false)
    const payload={action:'update_lead',target_id:'lead-fixture',notes:'Explicit replacement',rationale:'Saved evidence',confirm_proposal:true}
    await createWorkspaceProposal('task-fixture',payload,'request-fixture')
    assert.equal(requests[2].headers['Idempotency-Key'],'request-fixture')
    assert.deepEqual(JSON.parse(requests[2].body),payload)
    const {workspaceRequestOptions}=await server.ssrLoadModule('/src/services/workspaceMode.js')
    const mode=workspaceRequestOptions('knowledge',true)
    await sendChat('According to my policy','conversation-fixture',mode.useKnowledge,mode.planWithGemini)
    assert.equal(JSON.parse(requests[3].body).use_knowledge,true)
    assert.equal(JSON.parse(requests[3].body).plan_with_gemini,false)
  } finally {globalThis.fetch=originalFetch;await server.close()}
})
