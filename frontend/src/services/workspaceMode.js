// One explicit mode prevents a document question from inheriting business planning.
export function workspaceRequestOptions(mode, documentConsent) {
  if (!['chat', 'plan', 'knowledge'].includes(mode)) return null
  if (mode === 'knowledge' && documentConsent !== true) return null
  return { useKnowledge: mode === 'knowledge', planWithGemini: mode === 'plan' }
}
