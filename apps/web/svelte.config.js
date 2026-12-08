import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

/** @type {import('@sveltejs/kit').Config} */
const config = {
  preprocess: vitePreprocess(),
  kit: {
    // Fully static SPA: PocketBase serves the build from pb_public, and the
    // app must run offline, so there is no server-side rendering. With
    // ssr = false every prerendered page is the same client shell, so the
    // server's index.html fallback handles deep links.
    adapter: adapter(),
    // Absolute asset URLs, so the shared shell boots from any deep link.
    paths: { relative: false },
    serviceWorker: { register: false },
    // Use core's TypeScript source directly (dev, build, svelte-check). The web app never
    // depends on packages/core/dist being built first.
    alias: { '@mumble/core': '../../packages/core/src/index.ts' },
  },
};

export default config;
