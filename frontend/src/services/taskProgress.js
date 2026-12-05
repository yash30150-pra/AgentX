export function taskProgress(task) {
  const plan=task.result?.planning?.steps || [],results=task.result?.tools || []
  const counts={completed:0,skipped:0,failed:0,review_only:0}
  for(const step of plan) {
    const result=results.find(row=>row.step_id===step.step_id)
    if(result && Object.hasOwn(counts,result.status))counts[result.status]++
  }
  return {plan,results,counts,processed:Object.values(counts).reduce((sum,value)=>sum+value,0)}
}
