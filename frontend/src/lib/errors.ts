import { ApiError } from '../api/http';

const clip = (s: string) => (s.length > 160 ? `${s.slice(0, 157)}…` : s);

// Safe, useful text for any failure. Shows the error code and HTTP status; never a response body, token or password.
export function describeError(e: unknown, action = 'complete the request'): string {
  if (!(e instanceof ApiError)) return `Something unexpected went wrong while trying to ${action}. Please try again.`;
  const tag = `(${e.code}${e.status ? `, HTTP ${e.status}` : ''})`;
  const dev = import.meta.env.DEV;
  switch (e.code) {
    case 'network_error':
      return `Cannot reach the server. Check your internet connection and try again. ${tag}${dev ? ' Developer hint: check that the backend is running, VITE_API_BASE_URL, and CORS (or set VITE_DEV_PROXY_TARGET).' : ''}`;
    case 'invalid_response':
      return `The server answered, but not with API data, so the address may be wrong or the server may be down. ${tag}${dev ? ' Developer hint: for sample data run "npm run dev:mock"; otherwise set VITE_API_BASE_URL or VITE_DEV_PROXY_TARGET to the backend.' : ''}`;
    case 'contract_mismatch':
      return `${e.message} The app and the server disagree on the data format. ${tag}`;
  }
  return `${e.status >= 500 ? 'The server had a problem. ' : ''}${clip(e.message)} ${tag}`;
}
