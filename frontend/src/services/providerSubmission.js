export function latestProviderRequest() {
  let generation=0,active=true
  return {begin:()=>++generation, current:id=>active && id===generation,
    invalidate:()=>{generation++},dispose:()=>{active=false;generation++}}
}

export async function submitProvider({provider,recordId,credential,consent,analyze,aiConsent,clearCredential,request}) {
  if(!['hubspot','resend'].includes(provider) || consent!==true || !recordId.trim() || !credential || (analyze && aiConsent!==true)) throw new Error('Consent and input required')
  clearCredential()
  return request(provider,recordId.trim(),credential,Boolean(analyze))
}

export function providerFailure(status) {
  return ({400:'A request-scoped credential is required.',401:'Sign in again to continue.',404:'This exact record and credential are not authorized for your account.',422:'Check the record ID and transmission consent.',429:'Provider rate limit reached. Try again later.',503:'Provider access is disabled or temporarily unavailable.'})[status] || 'Provider request failed. Check access and provider availability.'
}
