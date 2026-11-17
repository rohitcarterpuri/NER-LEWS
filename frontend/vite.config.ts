import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'
import { resolve } from 'node:path'

// Two pages: the project page at / (static HTML + the design kit in public/assets) and the dashboard PWA at /app/.
// Dev: `npm run dev` proxies /api and /data to the FastAPI server on :8000.
export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg'],
      manifest: {
        name: 'NER LEWS: landslide early warning', short_name: 'NER-LEWS',
        description: 'Landslide risk monitoring and field reporting for North-East India',
        theme_color: '#f7f9fa', background_color: '#f7f9fa', display: 'standalone', start_url: '/app/', scope: '/',
        icons: [{ src: '/icon-192.png', sizes: '192x192', type: 'image/png' }, { src: '/icon-512.png', sizes: '512x512', type: 'image/png' }],
      },
      workbox: {
        maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
        globPatterns: ['**/*.{js,mjs,css,html,png,svg,ico,woff2}'],
        // the project page's design kit is not part of the offline app
        globIgnores: ['assets/ui/**', 'assets/motion/**', 'assets/backgrounds/**', 'assets/diagrams/**', 'assets/layout/**',
          'assets/moments/**', 'assets/effects/**', 'assets/icons/**', 'assets/system.*', 'landing/**', 'index.html'],
        navigateFallback: '/app/index.html',
        navigateFallbackAllowlist: [/^\/app/],
        navigateFallbackDenylist: [/^\/api/, /^\/data/],
        runtimeCaching: [
          { urlPattern: ({ url }) => url.pathname.startsWith('/data/'), handler: 'CacheFirst',
            options: { cacheName: 'basemap', expiration: { maxEntries: 60 } } },
          { urlPattern: ({ url, request }) => url.pathname.startsWith('/api/') && request.method === 'GET'
            && !url.pathname.endsWith('/stream') && !url.pathname.startsWith('/api/export/'), handler: 'NetworkFirst',
            options: { cacheName: 'api', networkTimeoutSeconds: 4, expiration: { maxEntries: 200 } } },
        ],
      },
    }),
  ],
  server: { proxy: { '/api': 'http://localhost:8000', '/data': 'http://localhost:8000' } },
  build: {
    chunkSizeWarningLimit: 3000,
    rollupOptions: { input: { main: resolve(__dirname, 'index.html'), app: resolve(__dirname, 'app/index.html') } },
  },
})
