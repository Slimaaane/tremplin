import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

/** Un guillemet français ne se retrouve jamais seul en fin ou en début de ligne. */
const guillemets: Plugin = {
  name: 'guillemets', enforce: 'pre',
  transform: (code, id) => (/\/src\/.*\.tsx?$/.test(id) ? { code: code.replaceAll('« ', '«\u00a0').replaceAll(' »', '\u00a0»'), map: null } : null),
}

export default defineConfig({
  plugins: [guillemets, react()],
  build: { outDir: 'dist', emptyOutDir: true, assetsInlineLimit: 0, chunkSizeWarningLimit: 900 },
})
