// Optional rendered regression: installed Chrome/Edge only, fresh private profile,
// loopback Vite fixture, synthetic content, no application API/provider calls.
import {createServer} from 'vite'
import {spawn} from 'node:child_process'
import {access,mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
import assert from 'node:assert/strict'
const frontend=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..'),root=path.dirname(frontend)
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const candidates=[process.env.AGENTX_TEST_BROWSER,'C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].filter(Boolean)
let browserPath
for(const candidate of candidates){try{await access(candidate);browserPath=candidate;break}catch{}}
if(!browserPath)throw new Error('No installed test browser; rendered verification unavailable. No dependency was installed.')
const tempRoot=path.join(root,'.tmp');await mkdir(tempRoot,{recursive:true})
const profile=await mkdtemp(path.join(tempRoot,'layout-browser-'))
let server,child,socket,passed=false
const results=[]
try{
 server=await createServer({root:frontend,envDir:profile,server:{host:'127.0.0.1',port:0,strictPort:true,hmr:false}})
 await server.listen()
 const origin='http://127.0.0.1:'+server.httpServer.address().port
 child=spawn(browserPath,['--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-sync','--disable-extensions','--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:'ignore'})
 let launchError;child.on('error',error=>{launchError=error.code})
 let lines
 for(let i=0;i<100;i++){if(launchError)throw new Error('Browser launch unavailable: '+launchError);try{lines=(await readFile(path.join(profile,'DevToolsActivePort'),'utf8')).trim().split('\n');break}catch{await sleep(100)}}
 if(!lines)throw new Error('Browser debugging endpoint did not start')
 const targets=await (await fetch('http://127.0.0.1:'+lines[0]+'/json/list')).json()
 const target=targets.find(row=>row.type==='page');assert.ok(target)
 socket=new WebSocket(target.webSocketDebuggerUrl)
 await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject})
 let serial=0;const pending=new Map()
 socket.onmessage=event=>{const message=JSON.parse(event.data);if(message.id && pending.has(message.id)){const {resolve,reject,timer}=pending.get(message.id);pending.delete(message.id);clearTimeout(timer);message.error?reject(new Error(message.error.message)):resolve(message.result)}}
 function call(method,params={}){return new Promise((resolve,reject)=>{const id=++serial;const timer=setTimeout(()=>{pending.delete(id);reject(new Error('Timed out: '+method))},15000);pending.set(id,{resolve,reject,timer});socket.send(JSON.stringify({id,method,params}))})}
 async function evaluate(expression){const result=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(result.exceptionDetails)throw new Error('Fixture evaluation failed: '+result.exceptionDetails.text);return result.result.value}
 async function waitFor(expression){for(let i=0;i<100;i++){if(await evaluate(expression))return;await sleep(50)}throw new Error('Rendered condition did not settle: '+expression)}
 await call('Page.enable')
 for(const width of [1440,768,390,320]){
  await call('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:false})
  await call('Page.navigate',{url:origin+'/tests/layout-fixture.html?view=workspace'})
  await waitFor('document.querySelectorAll(".ax-conversation-entry").length===20')
  const measurements=await evaluate(`(()=>{
   const list=document.querySelector('.ax-conversation-list'),entries=[...list.children];
   const rect=el=>{const r=el.getBoundingClientRect();return {top:r.top,bottom:r.bottom,left:r.left,right:r.right,height:r.height,width:r.width}};
   return {header:rect(document.querySelector('.ax-topbar')),main:rect(document.querySelector('#page-content')),titleHeading:rect(document.querySelector('.ax-page-heading')),rootOverflow:document.documentElement.scrollWidth>innerWidth,mainOverflow:document.querySelector('#page-content').scrollWidth>document.querySelector('#page-content').clientWidth+1,scrollable:list.scrollHeight>list.clientHeight,listDisplay:getComputedStyle(list).display,rows:entries.map(entry=>({row:rect(entry),title:rect(entry.querySelector('.ax-conversation-title')),id:rect(entry.querySelector('.ax-conversation-id')),lineHeight:parseFloat(getComputedStyle(entry.querySelector('.ax-conversation-title')).lineHeight),clamp:getComputedStyle(entry.querySelector('.ax-conversation-title')).webkitLineClamp,flexShrink:getComputedStyle(entry).flexShrink}))};
  })()`)
  assert.ok(measurements.main.top>=measurements.header.bottom-1,'Main region overlaps header at '+width)
  assert.ok(measurements.titleHeading.top>=measurements.header.bottom,'Heading clipped at '+width)
  assert.equal(measurements.rootOverflow,false,'Document overflow at '+width)
  assert.equal(measurements.mainOverflow,false,'Main horizontal overflow at '+width)
  assert.equal(measurements.scrollable,true,'History does not independently scroll at '+width)
  for(let i=0;i<measurements.rows.length;i++){
   const row=measurements.rows[i];assert.ok(row.title.height<=2*row.lineHeight+1,'Title exceeds two lines')
   assert.equal(row.clamp,'2');assert.equal(row.flexShrink,'0')
   assert.ok(row.id.top>=row.title.bottom-1,'ID overlaps title');assert.ok(row.id.bottom<=row.row.bottom,'ID outside row')
   assert.ok(row.title.right<=row.row.right+1 && row.title.left>=row.row.left-1,'Title overflows row')
   if(i)assert.ok(row.row.top>=measurements.rows[i-1].row.bottom-1,'Adjacent rows overlap')
  }
  await evaluate(`document.querySelector('.ax-conversation-entry:nth-child(2) button').click()`)
  await waitFor(`document.querySelector('.ax-conversation-entry:nth-child(2) button').getAttribute('aria-current')==='true'`)
  await evaluate(`document.querySelector('.ax-conversation-details').open=true`)
  const disclosure=await evaluate(`(()=>{const d=document.querySelector('.ax-conversation-details'),e=d.closest('.ax-conversation-entry'),n=e.nextElementSibling;return {expanded:d.open,full:d.querySelector('p').textContent.length,next:n.getBoundingClientRect().top,bottom:e.getBoundingClientRect().bottom}})()`)
  assert.equal(disclosure.expanded,true);assert.ok(disclosure.full>200);assert.ok(disclosure.next>=disclosure.bottom-1)
  await evaluate(`document.querySelector('.ax-conversation-details').open=false;document.querySelector('.ax-messages').scrollTop=130;document.querySelector('.ax-conversation-list').scrollTop=65`)
  const innerBefore=await evaluate(`({transcript:document.querySelector('.ax-messages').scrollTop,history:document.querySelector('.ax-conversation-list').scrollTop})`)
  for(const view of ['overview','agents','approvals','crm','support','knowledge','activity','system','workspace']){
   await evaluate(`document.querySelector('#page-content').scrollTop=500;document.querySelector('nav button[aria-label="'+${JSON.stringify({overview:'Overview',workspace:'AI Workspace',agents:'Agents',approvals:'Approvals',crm:'Sales & CRM',support:'Customer support',knowledge:'Knowledge',activity:'Execution history',system:'System & account'}[view])}+'"]').click()`)
   await waitFor(`document.querySelector('nav button[aria-current="page"]').getAttribute('aria-label')===${JSON.stringify({overview:'Overview',workspace:'AI Workspace',agents:'Agents',approvals:'Approvals',crm:'Sales & CRM',support:'Customer support',knowledge:'Knowledge',activity:'Execution history',system:'System & account'}[view])}`)
   await sleep(30)
   const current=await evaluate(`(()=>{const h=[...document.querySelectorAll('.ax-page-heading')].find(e=>e.getClientRects().length);return {mainScroll:document.querySelector('#page-content').scrollTop,heading:h.getBoundingClientRect().top,header:document.querySelector('.ax-topbar').getBoundingClientRect().bottom,window:scrollY}})()`)
   assert.equal(current.mainScroll,0,'Retained main scroll in '+view);assert.ok(current.heading>=current.header,'Clipped heading in '+view);assert.equal(current.window,0,'Unexpected window scroll')
  }
  assert.deepEqual(await evaluate(`({transcript:document.querySelector('.ax-messages').scrollTop,history:document.querySelector('.ax-conversation-list').scrollTop})`),innerBefore,'Internal scroll was reset')
  for(const [action,label] of [['back','System & account'],['forward','AI Workspace']]){
   await evaluate(`history.${action}()`)
   await waitFor(`document.querySelector('nav button[aria-current="page"]').getAttribute('aria-label')===${JSON.stringify(label)}`)
   assert.equal(await evaluate(`document.querySelector('#page-content').scrollTop`),0,'History navigation retained offset')
  }
  for(const view of ['overview','agents','approvals','crm','support','knowledge','activity','system','workspace']){
   await call('Page.navigate',{url:origin+'/tests/layout-fixture.html?view='+view})
   await waitFor(`new URLSearchParams(location.search).get('view')===${JSON.stringify(view)} && document.querySelector('.ax-page-heading')!==null`)
   const direct=await evaluate(`({heading:document.querySelector('.ax-page-heading').getBoundingClientRect().top,header:document.querySelector('.ax-topbar').getBoundingClientRect().bottom})`)
   assert.ok(direct.heading>=direct.header,'Direct navigation clipped '+view)
  }

  await evaluate(`document.querySelector('.ax-theme-control button[aria-label="Light"]').click()`)
  await waitFor(`document.documentElement.dataset.theme==='light' && document.querySelector('.ax-theme-control button[aria-label="Light"]').getAttribute('aria-checked')==='true'`)
  const lightSelection=await evaluate(`(()=>{const b=document.querySelector('.ax-theme-control button[aria-label="Light"]');return {theme:document.documentElement.dataset.theme,checked:b.getAttribute('aria-checked'),background:getComputedStyle(document.querySelector('.ax-app')).backgroundColor,text:getComputedStyle(document.querySelector('.ax-page-heading h1')).color}})()`)
  assert.equal(lightSelection.theme,'light');assert.equal(lightSelection.checked,'true');assert.notEqual(lightSelection.background,lightSelection.text)
  await evaluate(`document.querySelector('.ax-theme-control button[aria-label="Dark"]').click()`)
  await waitFor(`document.documentElement.dataset.theme==='dark' && document.querySelector('.ax-theme-control button[aria-label="Dark"]').getAttribute('aria-checked')==='true'`)
  const darkSelection=await evaluate(`(()=>{const b=document.querySelector('.ax-theme-control button[aria-label="Dark"]');return {theme:document.documentElement.dataset.theme,checked:b.getAttribute('aria-checked'),background:getComputedStyle(document.querySelector('.ax-app')).backgroundColor,text:getComputedStyle(document.querySelector('.ax-page-heading h1')).color}})()`)
  assert.equal(darkSelection.theme,'dark');assert.equal(darkSelection.checked,'true');assert.notEqual(darkSelection.background,darkSelection.text)
  await evaluate(`document.querySelector('.ax-theme-control button[aria-label="System Default"]').click()`)
  await waitFor(`document.querySelector('.ax-theme-control button[aria-label="System Default"]').getAttribute('aria-checked')==='true'`)
  const systemSelection=await evaluate(`({theme:document.documentElement.dataset.theme,checked:[...document.querySelectorAll('.ax-theme-control button')].find(b=>b.getAttribute('aria-label')==='System Default').getAttribute('aria-checked')})`)
  assert.ok(['light','dark'].includes(systemSelection.theme));assert.equal(systemSelection.checked,'true')

  await evaluate(`document.querySelector('#page-content').scrollTop=600;location.reload()`)
  await waitFor('document.querySelectorAll(".ax-conversation-entry").length===20')
  await waitFor('document.querySelector("#page-content").scrollTop===0')
  const shot=await call('Page.captureScreenshot',{format:'png'})
  const screenshot=path.join(root,'deliverables','screenshots','synthetic-layout-'+width+'.png')
  await mkdir(path.dirname(screenshot),{recursive:true});await writeFile(screenshot,Buffer.from(shot.data,'base64'))
  results.push({width,rows:measurements.rows.length,geometry:{header_bottom:measurements.header.bottom,main_top:measurements.main.top,heading_top:measurements.titleHeading.top,minimum_row_gap:Math.min(...measurements.rows.slice(1).map((row,i)=>row.row.top-measurements.rows[i].row.bottom)),maximum_visible_title_lines:Math.max(...measurements.rows.map(row=>row.title.height/row.lineHeight))},non_overlapping:true,two_line_titles:true,ids_separate:true,headings_clear:true,main_no_horizontal_overflow:true,internal_scroll_preserved:true,all_nine_direct_views:true,back_forward_top:true,refresh_top:true,theme_light_verified:true,theme_dark_verified:true,theme_system_verified:true,light_selection:lightSelection,dark_selection:darkSelection,system_selection:systemSelection,screenshot:path.relative(root,screenshot).replaceAll('\\','/')})
 }
 passed=true
}finally{
 if(socket?.readyState===1){try{socket.send(JSON.stringify({id:999999,method:'Browser.close'}));await sleep(500)}catch{}socket.close()}
 if(child && child.exitCode===null)child.kill()
 await server?.close()
 // Only the newly allocated fixture profile below this workspace's .tmp may be removed.
 if(path.dirname(path.resolve(profile))===path.resolve(tempRoot))await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:200})
 await writeFile(path.join(root,'deliverables','LAYOUT_RENDER_VERIFICATION.json'),JSON.stringify({scope:'Synthetic isolated browser rendering; actual shell, CSS and conversation history; no authentication/backend/live records',passed,results},null,2)+'\n')
}
console.log(JSON.stringify({passed,viewports:results.length,results}))
