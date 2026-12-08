import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

// Tests cover src/lib (plain TypeScript: storage and session logic), not Svelte components.
export default defineConfig({
  resolve: {
    alias: {
      '@mumble/core': fileURLToPath(new URL('../../packages/core/src/index.ts', import.meta.url)),
    },
  },
  test: {
    include: ['src/lib/**/*.test.ts'],
    setupFiles: ['fake-indexeddb/auto'],
  },
});
