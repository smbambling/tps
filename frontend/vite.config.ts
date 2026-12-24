/// <reference types="vitest/config" />
import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

const apiTarget = process.env.VITE_API_PROXY_TARGET ?? 'http://localhost:8000'
const testsDir = path.resolve(import.meta.dirname, '../tests/frontend')
const srcEntry = path.resolve(import.meta.dirname, './src/main.tsx')

// Tests live in ../tests/frontend, outside this package, so Node-style lookup
// from there never reaches frontend/node_modules. Resolve their bare imports
// as if they were imported from src/.
function resolveTestDepsFromFrontend(): Plugin {
  return {
    name: 'tps:resolve-test-deps-from-frontend',
    enforce: 'pre',
    async resolveId(id, importer, options) {
      if (!importer?.startsWith(testsDir) || /^[./]|^@\//.test(id) || id.startsWith('\0')) {
        return null
      }
      return this.resolve(id, srcEntry, { ...options, skipSelf: true })
    },
  }
}

export default defineConfig({
  cacheDir: path.resolve(import.meta.dirname, './node_modules/.vite'),
  plugins: [react(), tailwindcss(), resolveTestDepsFromFrontend()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': { target: apiTarget, changeOrigin: true },
      '/health': { target: apiTarget, changeOrigin: true },
    },
    fs: { allow: ['..'] },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    dir: testsDir,
    include: ['**/*.test.{ts,tsx}'],
    setupFiles: [path.resolve(import.meta.dirname, './src/test/setup.ts')],
  },
})
