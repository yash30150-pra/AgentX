import test from 'node:test'
import assert from 'node:assert/strict'
import React from 'react'
import {renderToStaticMarkup} from 'react-dom/server'
import {createServer} from 'vite'
import {latestProviderRequest,submitProvider,providerFailure} from '../src/services/providerSubmission.js'

test('provider and AI consent are independent; credentials clear before any transmission',async()=>{
  let cleared=false,calls=0
  const input={provider:'resend',recordId:' fixture-id ',credential:'synthetic-key',consent:false,analyze:true,aiConsent:false,
    clearCredential:()=>{cleared=true},request:async()=>{calls++}}
  await assert.rejects(submitProvider(input));assert.equal(calls,0)
  input.consent=true;await assert.rejects(submitProvider(input));assert.equal(calls,0)
  input.aiConsent=true
  input.request=async(p,id,key,analyze)=>{assert.equal(cleared,true);assert.equal(id,'fixture-id');assert.equal(key,'synthetic-key');assert.equal(analyze,true);return {event:'delivered'}}
  assert.deepEqual(await submitProvider(input),{event:'delivered'})
  cleared=false;input.request=async()=>{assert.equal(cleared,true);throw new Error('private provider body')}
  await assert.rejects(submitProvider(input));assert.equal(cleared,true)
  assert.match(providerFailure(404),/not authorized/);assert.match(providerFailure(429),/rate limit/)
  assert.doesNotMatch(providerFailure(500),/private/)
})

test('late provider responses cannot replace newer results or cross unmount/session changes',()=>{
  const tracker=latestProviderRequest(),first=tracker.begin(),second=tracker.begin()
  assert.equal(tracker.current(first),false);assert.equal(tracker.current(second),true)
  tracker.invalidate();assert.equal(tracker.current(second),false)
  const third=tracker.begin();tracker.dispose();assert.equal(tracker.current(third),false)
})

test('provider panel masks credentials and labels review-only evidence without unsafe HTML',async()=>{
  const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom'})
  try{
    const {default:Panel}=await server.ssrLoadModule('/src/components/ProviderLookup.jsx')
    const html=renderToStaticMarkup(React.createElement(Panel))
    assert.match(html,/type="password"/);assert.match(html,/autoComplete="off"/)
    assert.match(html,/Resend delivery status/);assert.match(html,/HubSpot company/)
    assert.match(html,/No email sending/);assert.match(html,/<button disabled=""/)
    const {default:Workspace}=await server.ssrLoadModule('/src/components/Workspace.jsx')
    const workspace=renderToStaticMarkup(React.createElement(Workspace))
    assert.equal((workspace.match(/HubSpot company/g)||[]).length,1)
    const {default:Review}=await server.ssrLoadModule('/src/components/ProviderEvidenceReview.jsx')
    const review=renderToStaticMarkup(React.createElement(Review,{result:{handled_by:'support',analysis_status:'reviewed',facts:[{source_index:0,quote:'<script>unsafe</script>'}],review_only_next_steps:['Ask a human.']}}))
    assert.doesNotMatch(review,/<script>/);assert.match(review,/EXTERNAL_PROVIDER_EVIDENCE/)
    assert.match(review,/does not authorize business actions/)
    const {default:Snapshot}=await server.ssrLoadModule('/src/components/ProviderEvidenceSnapshot.jsx')
    const snapshot=renderToStaticMarkup(React.createElement(Snapshot,{snapshot:{provider:'tavily',captured_at:'synthetic-time',evidence:{sources:[{title:'<script>unsafe</script>',url:'javascript:alert(1)',excerpt:'Untrusted external excerpt'}]}}}))
    assert.doesNotMatch(snapshot,/<script>|href="javascript:/)
    assert.match(snapshot,/Historical evidence/);assert.match(snapshot,/Untrusted external excerpt/)
  }finally{await server.close()}
})

test('authenticated provider requests keep credentials in headers and never the persisted body',async()=>{
  const originalFetch=globalThis.fetch,requests=[]
  const server=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom',plugins:[{name:'synthetic-session',enforce:'pre',load(id){
    if(id.replaceAll('\\','/').endsWith('/src/services/supabase.js'))return "export const supabase={auth:{getSession:async()=>({data:{session:{access_token:'synthetic-session'}}})}}"
  }}]})
  try{
    globalThis.fetch=async(url,options)=>{requests.push({url,options});return {ok:true,json:async()=>({})}}
    const api=await server.ssrLoadModule('/src/services/api.js')
    await api.lookupProviderRecord('resend','fixture','synthetic-provider-key')
    await api.analyzeProviderEvidence('hubspot',{record_id:'123',confirm_external_transmission:true,confirm_ai_transmission:true,specialist:'sales'},'synthetic-provider-key')
    await api.analyzeProviderEvidence('tavily',{query:'Public query',confirm_external_transmission:true,confirm_ai_transmission:true},'synthetic-research-key')
    for(const {options} of requests){assert.equal(options.headers.Authorization,'Bearer synthetic-session');assert.equal(options.cache,'no-store');assert.doesNotMatch(options.body,/synthetic-(provider|research)-key/)}
    assert.equal(requests[1].options.headers['X-AgentX-Provider-Key'],'synthetic-provider-key')
    assert.equal(requests[2].options.headers['X-AgentX-Tavily-Key'],'synthetic-research-key')
  }finally{globalThis.fetch=originalFetch;await server.close()}
})
