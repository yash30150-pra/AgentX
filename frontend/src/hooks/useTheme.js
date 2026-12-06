import { useEffect, useState } from 'react'

export const THEME_STORAGE_KEY = 'agentx.appearance'
export const THEME_OPTIONS = [
  ['light', 'Light'],
  ['dark', 'Dark'],
  ['system', 'System Default'],
]

export function normalizeTheme(value) {
  return THEME_OPTIONS.some(([key]) => key === value) ? value : 'system'
}

export function resolveTheme(preference, mediaQueryMatch) {
  if (preference === 'light' || preference === 'dark') return preference
  if (typeof mediaQueryMatch === 'boolean') return mediaQueryMatch ? 'dark' : 'light'
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return 'dark'
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function getStoredTheme() {
  if (typeof window === 'undefined') return 'system'
  try {
    return normalizeTheme(window.localStorage.getItem(THEME_STORAGE_KEY))
  } catch {
    return 'system'
  }
}

export function applyTheme(preference) {
  const normalized = normalizeTheme(preference)
  const resolved = resolveTheme(normalized)
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = resolved
    document.documentElement.style.colorScheme = resolved
  }
  return { preference: normalized, resolved }
}

export default function useTheme() {
  const [preference, setPreference] = useState(getStoredTheme)

  useEffect(() => {
    applyTheme(preference)
  }, [preference])

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return undefined
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const syncSystem = () => {
      if (normalizeTheme(preference) === 'system') applyTheme('system')
    }
    media.addEventListener?.('change', syncSystem)
    return () => media.removeEventListener?.('change', syncSystem)
  }, [preference])

  useEffect(() => {
    if (typeof window === 'undefined') return undefined
    const syncStorage = event => {
      if (event.key === THEME_STORAGE_KEY) setPreference(getStoredTheme())
    }
    window.addEventListener('storage', syncStorage)
    return () => window.removeEventListener('storage', syncStorage)
  }, [])

  function setTheme(next) {
    const normalized = normalizeTheme(next)
    setPreference(normalized)
    try {
      window?.localStorage?.setItem(THEME_STORAGE_KEY, normalized)
    } catch {
      // Device-local persistence is optional when browser storage is unavailable.
    }
    applyTheme(normalized)
  }

  return {
    preference,
    resolved: resolveTheme(preference),
    setTheme,
  }
}
