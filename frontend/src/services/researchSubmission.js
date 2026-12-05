export function safeSourceUrl(value) {
  try {
    const url = new URL(value)
    if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) return null
    return url.href
  } catch { return null }
}

export async function submitResearch({ query, credential, consent, clearCredential, request }) {
  if (consent !== true || !query.trim() || !credential) throw new Error('Consent and input required')
  clearCredential()
  return request(query.trim(), credential)
}
