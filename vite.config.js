import { resolve } from 'node:path';
import { defineConfig } from 'vite';

// Every experiment is its own page: add a folder under experiments/ and list it here.
export default defineConfig({
  build: {
    rollupOptions: {
      input: {
        main: resolve(import.meta.dirname, 'index.html'),
        specimen: resolve(import.meta.dirname, 'experiments/specimen/index.html'),
        login: resolve(import.meta.dirname, 'login/index.html'),
        home: resolve(import.meta.dirname, 'home/index.html'),
        artifacts: resolve(import.meta.dirname, 'artifacts/index.html'),
        brain: resolve(import.meta.dirname, 'brain/index.html'),
        brainGraph: resolve(import.meta.dirname, 'brain/graph/index.html'),
        readingframe: resolve(import.meta.dirname, 'readingframe/index.html'),
        readingframePrivacy: resolve(import.meta.dirname, 'readingframe/privacy/index.html'),
      },
    },
  },
});
