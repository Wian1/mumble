import { sveltekit } from '@sveltejs/kit/vite';
import { SvelteKitPWA } from '@vite-pwa/sveltekit';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [
    sveltekit(),
    SvelteKitPWA({
      registerType: 'autoUpdate',
      // .json gets a correct Content-Type from PocketBase's static server on
      // every OS; .webmanifest falls back to text/plain without a mime table.
      manifestFilename: 'manifest.json',
      manifest: {
        name: 'Mumble',
        short_name: 'Mumble',
        description: 'Spaced-repetition language trainer',
        lang: 'en',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        background_color: '#f7f5f0',
        theme_color: '#2f5d50',
        icons: [
          { src: '/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: '/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        // json: the decks in static/decks/ must be precached for offline use.
        globPatterns: [
          'client/**/*.{js,css,ico,png,svg,webp,woff,woff2,json}',
          'prerendered/**/*.html',
        ],
        // The French deck is about 0.6 MB; the default 2 MiB limit leaves room for growth.
        maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
        navigateFallback: '/',
        navigateFallbackDenylist: [/^\/api\//, /^\/_\//, /^\/audio\//],
        // Sentence clips (ADR 0008): about 10 MB per 1,500 items, too much to precache on the
        // first visit. Each clip is cached the first time it is fetched (sessions prefetch
        // their own), then served from the cache, including the range requests <audio> makes.
        runtimeCaching: [
          {
            urlPattern: /\/audio\/[^/]+\/[0-9a-f]+\.mp3$/,
            handler: 'CacheFirst',
            options: {
              cacheName: 'mumble-audio',
              expiration: { maxEntries: 20000 },
              cacheableResponse: { statuses: [200] },
              rangeRequests: true,
            },
          },
        ],
      },
    }),
  ],
});
