export function humanLabel(value='unknown') {
 return String(value).replaceAll('_',' ').replace(/\b[a-z]/g,c=>c.toUpperCase()).replace(/\b(Crm|Api|Id|Ai)\b/g,word=>word.toUpperCase())
}
export function taskDistribution(tasks=[]) {
 const counts=new Map()
 for(const task of tasks){const status=task.status || 'unknown';counts.set(status,(counts.get(status)||0)+1)}
 return [...counts].sort(([a],[b])=>a.localeCompare(b)).map(([status,count])=>({status,count}))
}
export function readinessPresentation(data) {
 if(!data)return {state:'error',label:'Readiness unavailable',message:'No dependency observations available.'}
 if(data.database!=='connected')return {state:'error',label:'Database readiness unavailable',message:'The readiness probe did not verify database connectivity.'}
 if(['missing','incompatible'].includes(data.checkpoints))return {state:'error',label:'Checkpoint attention required',message:'Database connected; checkpoint storage is '+data.checkpoints+'.'}
 if(data.worker_connection==='not_observed')return {state:'attention',label:'Worker connection not observed',message:'Database connected. No worker session observed; this is not a backend or database failure.'}
 if(data.worker_connection==='unknown')return {state:'attention',label:'Worker observation unavailable',message:'Database connected; worker availability could not be established.'}
 if(data.status==='ready')return {state:'connected',label:'Required dependencies ready',message:data.checkpoints==='not_required'?'Sandbox checkpoints and worker are not required by current configuration.':'Checkpoint version compatible; worker connection observed, not a responsiveness guarantee.'}
 return {state:'attention',label:'Readiness not established',message:'Review the separate dependency observations below.'}
}
