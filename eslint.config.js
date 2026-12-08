import js from '@eslint/js';
import svelte from 'eslint-plugin-svelte';
import globals from 'globals';
import ts from 'typescript-eslint';
import svelteConfig from './apps/web/svelte.config.js';

export default ts.config(
  {
    ignores: [
      '**/node_modules/',
      '**/dist/',
      '**/build/',
      '**/.svelte-kit/',
      'server/pocketbase/pb_data/',
      'server/pocketbase/pb_public/',
      'pipeline/',
    ],
  },
  js.configs.recommended,
  ...ts.configs.recommended,
  ...svelte.configs.recommended,
  {
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
  },
  {
    // PocketBase migrations and hooks run in PocketBase's embedded JS VM, which provides these
    // globals; the triple-slash reference to pb_data/types.d.ts is PocketBase's own convention.
    files: ['server/pocketbase/pb_migrations/**/*.js', 'server/pocketbase/pb_hooks/**/*.js'],
    languageOptions: {
      globals: { migrate: 'readonly', Collection: 'readonly', $app: 'readonly' },
    },
    rules: { '@typescript-eslint/triple-slash-reference': 'off' },
  },
  {
    files: ['**/*.svelte', '**/*.svelte.ts', '**/*.svelte.js'],
    languageOptions: {
      parserOptions: {
        projectService: true,
        extraFileExtensions: ['.svelte'],
        parser: ts.parser,
        svelteConfig,
      },
    },
  },
);
