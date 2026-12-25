/// <reference types="vitest/config" />
import { defineConfig } from 'vite';

// Dev server proxies /api to the FastAPI backend, stripping the /api prefix
// so that /api/v1/trips maps to http://localhost:8001/v1/trips.
export default defineConfig({
  oxc: {
    jsx: { runtime: 'automatic' },
  },
  build: {
    chunkSizeWarningLimit: 1000,
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8001',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./tests/setup.ts'],
    include: ['tests/**/*.test.{ts,tsx}'],
  },
});
