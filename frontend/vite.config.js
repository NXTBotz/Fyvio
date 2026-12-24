import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'path'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  // Absolute base: the backend serves index.html for client-side routes such
  // as /mov/123, so "./" would make the browser look for /mov/assets/*.js.
  base: '/',
  build: {
    // Default output folder (frontend/dist). The Dockerfile copies it to
    // /app/static, which is where the FastAPI backend serves it from.
    outDir: 'dist',
    emptyOutDir: true,
  },
  server: {
    // Local development: `npm run dev` (port 5173) forwards API calls to the
    // backend started with `python -m backend` (port 8000), so no CORS setup
    // and no VITE_BASE_URL are needed.
    proxy: {
      '/api': 'http://localhost:8000',
      '/dl': 'http://localhost:8000',
    },
  },
  resolve: {
    alias: {
      '@': resolve(__dirname, './src'),
    },
  },
})
