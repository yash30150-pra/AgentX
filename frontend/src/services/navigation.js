export const views=['overview','workspace','agents','approvals','crm','support','knowledge','activity','system']
export function initialView(search='',hash='') {const view=new URLSearchParams(search).get('view');return views.includes(view)?view:new URLSearchParams(hash.replace(/^#/, '')).has('conversation')?'workspace':'overview'}
export function viewUrl(href,view){const url=new URL(href);if(views.includes(view))url.searchParams.set('view',view);return url.pathname+url.search+url.hash}
export function loadedMetrics(tasks=[]) {return {completed:tasks.filter(x=>x.status==='completed').length,failed:tasks.filter(x=>['failed','interrupted','review_required'].includes(x.status)).length,pending:tasks.filter(x=>!['completed','failed','interrupted','review_required','cancelled','rejected','expired'].includes(x.status)).length}}

// Reset only the outer viewport; mounted transcript/history scrollers retain position.
export function focusViewStart(browser, content) {
 content?.focus({preventScroll:true})
 browser.scrollTo({top:0,left:0,behavior:'instant'})
}
