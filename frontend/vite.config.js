import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Builds straight into Django's static folder, with fixed file names.
export default defineConfig({
  plugins: [react()],
  base: '/static/transfer/',
  build: {
    outDir: '../transfer/static/transfer',
    emptyOutDir: true,
    rollupOptions: {
      input: 'src/main.jsx',
      output: {
        entryFileNames: 'app.js',
        assetFileNames: (a) => (a.names?.[0]?.endsWith('.css') ? 'app.css' : 'fonts/[name][extname]'),
      },
    },
  },
});
