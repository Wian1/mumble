import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

// One version name per build process. Kit's default is Date.now() at config load, and the
// config is loaded more than once per build (client, server, prerender); when the loads land
// on different milliseconds the shell HTML and the client chunks disagree on the
// `__sveltekit_<hash>` global and the app fails to start. The env var survives re-evaluation.
const buildId = (process.env.MUMBLE_BUILD_ID ??= String(Date.now()));

/** @type {import('@sveltejs/kit').Config} */
const config = {
  preprocess: vitePreprocess(),
  kit: {
    version: { name: buildId },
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
