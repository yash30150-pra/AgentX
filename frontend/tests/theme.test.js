import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { normalizeTheme, resolveTheme, THEME_OPTIONS } from '../src/hooks/useTheme.js'

test('theme normalization and system resolution cover valid and invalid preferences', () => {
  assert.equal(normalizeTheme('light'), 'light')
  assert.equal(normalizeTheme('dark'), 'dark')
  assert.equal(normalizeTheme('system'), 'system')
  assert.equal(normalizeTheme('unexpected'), 'system')
  assert.equal(normalizeTheme(null), 'system')
  assert.equal(resolveTheme('light', true), 'light')
  assert.equal(resolveTheme('dark', false), 'dark')
  assert.equal(resolveTheme('system', true), 'dark')
  assert.equal(resolveTheme('system', false), 'light')
})

test('header and appearance controls render synchronized three-option choices', async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false }, appType: 'custom' })
  try {
    const { ThemeControl } = await server.ssrLoadModule('/src/components/ThemeControl.jsx')
    const compact = renderToStaticMarkup(React.createElement(ThemeControl))
    const previews = renderToStaticMarkup(React.createElement(ThemeControl, { appearance: 'previews' }))
    for (const label of ['Light', 'Dark', 'System Default']) {
      assert.ok(compact.includes(label) || compact.includes('System'), label)
      assert.ok(previews.includes(label), label)
    }
    assert.match(compact,/role="radiogroup"/)
    assert.match(previews,/aria-checked="true"/)
  } finally {
    await server.close()
  }
})

test('theme architecture contains centralized tokens and persisted storage key', async () => {
  const css = await readFile('src/index.css', 'utf8')
  const html = await readFile('index.html', 'utf8')
  const hook = await readFile('src/hooks/useTheme.js', 'utf8')
  assert.match(css,/--ax-bg:/)
  assert.match(css,/\[data-theme="light"\]/)
  assert.match(css,/prefers-reduced-motion/)
  assert.match(html,/agentx\.appearance/)
  assert.match(hook,/agentx\.appearance/)
  assert.match(hook,/prefers-color-scheme: dark/)
  assert.equal(THEME_OPTIONS.length, 3)
})
