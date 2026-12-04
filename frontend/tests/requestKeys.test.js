import test from 'node:test'
import assert from 'node:assert/strict'
import { createRequestKeys } from '../src/services/requestKeys.js'

test('unchanged retry reuses key; changed or confirmed request gets a new one', () => {
  let next = 0
  const requests = createRequestKeys(() => String(++next))
  assert.equal(requests.keyFor('sales', { company: 'A' }), '1')
  assert.equal(requests.keyFor('sales', { company: 'A' }), '1')
  assert.equal(requests.keyFor('sales', { company: 'B' }), '2')
  assert.equal(requests.keyFor('email', { company: 'B' }), '3')
  requests.clear('sales')
  assert.equal(requests.keyFor('sales', { company: 'B' }), '4')
})

test('opaque retry key survives reload without saving the request payload', () => {
  const values = new Map()
  const storage = { getItem: key => values.get(key), setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key) }
  const first = createRequestKeys(() => 'opaque-id', storage)
  assert.equal(first.keyFor('sales', { company: 'private' }), 'opaque-id')
  assert.equal(JSON.stringify([...values]).includes('private'), false)
  const reloaded = createRequestKeys(() => 'new-id', storage)
  assert.equal(reloaded.keyFor('sales', { company: 'private' }), 'opaque-id')
  reloaded.clear('sales')
  assert.equal(reloaded.keyFor('sales', { company: 'private' }), 'new-id')
})
