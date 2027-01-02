import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // The backend only accepts calls from http://localhost:5173, so never move to another port.
    port: 5173,
    strictPort: true,
    // contract/ sits outside this folder. Allow that one folder only.
    fs: { allow: ['.', '../contract'] },
  },
})
