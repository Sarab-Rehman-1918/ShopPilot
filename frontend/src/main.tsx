import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { apiMode } from './lib/mode';
import { App } from './app/App';
import { AuthProvider } from './features/auth/AuthContext';
import './styles/global.css';

async function boot() {
  // One rule (src/lib/mode.ts) decides mock vs live, and the UI badge reads the same rule.
  const mode = apiMode();
  console.info(`[ShopPilot] ${mode.label}`);
  if (mode.warning) console.warn(`[ShopPilot] ${mode.warning}`);
  // `import.meta.env.DEV` is replaced by `false` in production builds, so this whole branch (and the msw chunk) is removed.
  if (import.meta.env.DEV && mode.kind === 'mock') {
    try {
      await (await import('./mocks/browser')).enableMocks();
    } catch {
      document.getElementById('root')!.textContent = 'Mock mode could not start (the MSW worker script is missing). Run "npm run dev:mock", or use live mode. See README.';
      return;
    }
  }
  const client = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <QueryClientProvider client={client}>
        <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <AuthProvider>
            <App />
          </AuthProvider>
        </BrowserRouter>
      </QueryClientProvider>
    </StrictMode>,
  );
}
void boot();
