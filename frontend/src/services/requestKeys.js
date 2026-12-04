// Persist only opaque request identifiers in this tab; action content stays in memory.
export function createRequestKeys(generate = () => crypto.randomUUID(), storage = globalThis.sessionStorage) {
  const requests = new Map()
  const storageKey = slot => `agentx-request:${slot}`
  return {
    keyFor(slot, payload) {
      const signature = JSON.stringify(payload)
      const previous = requests.get(slot)
      if (previous?.signature === signature) return previous.id
      // After reload the previous payload is unknown. Reuse the key so the
      // server either replays the original request or rejects changed input.
      const id = previous ? generate() : (storage?.getItem(storageKey(slot)) || generate())
      requests.set(slot, { signature, id })
      storage?.setItem(storageKey(slot), id)
      return id
    },
    clear(slot) { requests.delete(slot); storage?.removeItem(storageKey(slot)) },
  }
}
