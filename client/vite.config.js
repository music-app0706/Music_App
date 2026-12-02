import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    // Lets imports start with "@/" instead of long "../../" paths.
    // "@/components/ui/button" means "src/components/ui/button".
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
    },
  },
  server: {
    // Send any request starting with /api to the backend on port 8000,
    // without the /api part. So /api/health goes to localhost:8000/health.
    // The live server will do the same thing with Caddy.
    proxy: {
      '/api': {
        target: process.env.API_URL ?? 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
    },
  },
})
