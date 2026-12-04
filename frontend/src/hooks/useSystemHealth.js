import { useEffect, useState } from 'react'
import { getApiHealth, getDatabaseHealth } from '../services/api'

const initial = { state: 'loading', message: 'Checking connection…' }
export function useSystemHealth() {
  const [api, setApi] = useState(initial)
  const [database, setDatabase] = useState(initial)
  useEffect(() => {
    getApiHealth().then(data => setApi({ state: 'connected', message: data.status })).catch(() => setApi({ state: 'error', message: 'API unavailable' }))
    getDatabaseHealth().then(data => setDatabase({ state: data.status === 'connected' ? 'connected' : 'disconnected', message: data.message })).catch(() => setDatabase({ state: 'error', message: 'Health check unavailable' }))
  }, [])
  return { api, database }
}
