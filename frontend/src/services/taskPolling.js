export function watchTaskProgress({load,onRows,onError,onLoading,executing,maxRequests=150,schedule=setTimeout,cancel=clearTimeout}) {
  let active=true,timer,requests=0
  const controller=new AbortController()
  async function poll() {
    try {
      const rows=await load(controller.signal)
      if(!active)return
      onRows(rows)
      if(executing || rows.some(row=>row.status==='running')) {
        if(++requests<maxRequests)timer=schedule(poll,2000)
        else onError('Automatic progress checks paused after five minutes. Refresh to continue.')
      }
    } catch {
      if(active)onError('Progress could not be refreshed. Saved results below may be out of date. Refresh to retry.')
    } finally { if(active)onLoading(false) }
  }
  poll()
  return ()=>{active=false;cancel(timer);controller.abort()}
}
