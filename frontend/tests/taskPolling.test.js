import test from 'node:test'
import assert from 'node:assert/strict'
import { watchTaskProgress } from '../src/services/taskPolling.js'
const settle=()=>new Promise(resolve=>setImmediate(resolve))

test('polls sequentially, shows persisted progress and stops at its bound',async()=>{
  const queue=[],seen=[],errors=[]
  let calls=0
  const stop=watchTaskProgress({load:async()=>{calls++;return [{status:'running',result:{active_step:'step-'+calls}}]},onRows:rows=>seen.push(rows),onError:error=>errors.push(error),onLoading:()=>{},executing:false,maxRequests:2,schedule:callback=>{queue.push(callback);return 1},cancel:()=>{}})
  await settle()
  assert.equal(calls,1);assert.equal(queue.length,1)
  await queue.shift()()
  assert.equal(calls,2);assert.equal(queue.length,0)
  assert.equal(seen[1][0].result.active_step,'step-2');assert.equal(errors.length,1)
  stop()
})

test('changing conversation aborts and ignores an older in-flight response',async()=>{
  let resolve,signal
  const seen=[],errors=[]
  const stop=watchTaskProgress({load:value=>{signal=value;return new Promise(done=>{resolve=done})},onRows:rows=>seen.push(rows),onError:error=>errors.push(error),onLoading:()=>{},executing:true})
  stop();resolve([{status:'completed',result:{response:'Old success'}}]);await settle()
  assert.equal(signal.aborted,true);assert.equal(seen.length,0);assert.equal(errors.length,0)
})

test('terminal task stops polling and a network failure exposes a safe error',async()=>{
  for(const failure of [false,true]) {
    const errors=[];let scheduled=false
    const stop=watchTaskProgress({load:async()=>{if(failure)throw new Error('private provider detail');return [{status:'completed'}]},onRows:()=>{},onError:error=>errors.push(error),onLoading:()=>{},executing:false,schedule:()=>{scheduled=true},cancel:()=>{}})
    await settle();assert.equal(scheduled,false);assert.equal(errors.length,failure?1:0)
    assert.ok(errors.every(error=>!error.includes('private')));stop()
  }
})
