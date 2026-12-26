// Browser entry for the mock layer. Only imported from main.tsx behind `import.meta.env.DEV && mode === mock`.
import { setupWorker } from 'msw/browser';
import { createHandlers } from './handlers';

export async function enableMocks(): Promise<void> {
  const worker = setupWorker(...createHandlers());
  await worker.start({ onUnhandledRequest: 'bypass', quiet: true }); // non-API requests (the app's own files) pass through
}
