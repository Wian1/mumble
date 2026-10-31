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
        globPatterns: ['client/**/*.{js,css,ico,png,svg,webp,woff,woff2}', 'prerendered/**/*.html'],
        navigateFallback: '/',
        navigateFallbackDenylist: [/^\/api\//, /^\/_\//],
      },
    }),
  ],
});
