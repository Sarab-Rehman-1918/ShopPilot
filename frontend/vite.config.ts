import { defineConfig } from 'vitest/config';
import { loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode, command }) => {
  const env = loadEnv(mode, '.', '');
  const target = env.VITE_DEV_PROXY_TARGET;
  // The MSW worker script lives in mock-public and is served only by the dev server in mock mode, so it can never reach dist/.
  const mocks = command === 'serve' && env.VITE_ENABLE_MOCKS === 'true';
  return {
    plugins: [react()],
    publicDir: mocks ? 'mock-public' : 'public',
    server: target ? { proxy: { '/api': { target, changeOrigin: true } } } : undefined,
    test: { environment: 'jsdom', setupFiles: ['src/test/setup.ts'], include: ['src/**/*.test.ts', 'src/**/*.test.tsx'] },
  };
});
