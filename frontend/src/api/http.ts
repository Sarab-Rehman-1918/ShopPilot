// Single HTTP entry point. Paths come from API_INTEGRATION.md only. Never log the token.
import { apiBase } from '../lib/mode';
import { clearSession, loadSession } from '../features/auth/sessionStorageAdapter';

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message);
  }
}

type Query = Record<string, string | number | boolean | undefined>;
let onUnauthorized: (() => void) | null = null;
export const setUnauthorizedHandler = (fn: (() => void) | null) => {
  onUnauthorized = fn;
};

const base = apiBase();

export async function request<T>(
  path: string,
  opts: { method?: string; body?: unknown; query?: Query } = {},
): Promise<T> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(opts.query ?? {})) if (v !== undefined) qs.set(k, String(v));
  const headers: Record<string, string> = { Accept: 'application/json' };
  const session = loadSession();
  if (session) headers.Authorization = `Bearer ${session.token}`;
  const isForm = typeof FormData !== 'undefined' && opts.body instanceof FormData;
  if (opts.body !== undefined && !isForm) headers['Content-Type'] = 'application/json';

  let res: Response;
  try {
    res = await fetch(`${base}${path}${qs.size ? `?${qs}` : ''}`, {
      method: opts.method ?? 'GET',
      headers,
      body: opts.body === undefined ? undefined : isForm ? (opts.body as FormData) : JSON.stringify(opts.body),
    });
  } catch {
    throw new ApiError(0, 'network_error', 'Cannot reach the server. Check your connection and try again.');
  }
  if (res.status === 401) {
    clearSession();
    onUnauthorized?.();
  }
  let data: unknown = null;
  let parsed = true;
  try { data = await res.json(); } catch { parsed = false; }
  if (!parsed) {
    // e.g. an HTML page from the dev server when no backend or mock is running. The body is never shown.
    throw new ApiError(res.status, 'invalid_response', 'The server answered with something that is not API data.', { contentType: res.headers.get('content-type') });
  }
  if (!res.ok) {
    const e = (data as { error?: { code?: string; message?: string; details?: unknown } } | null)?.error;
    throw new ApiError(res.status, e?.code ?? 'unknown_error', e?.message ?? `The server returned an error (HTTP ${res.status}).`, e?.details);
  }
  return data as T;
}

// Authenticated binary fetch (the PDF endpoint needs the bearer header, so a plain link cannot be used).
export async function requestBlob(path: string): Promise<Blob> {
  const headers: Record<string, string> = { Accept: 'application/pdf' };
  const session = loadSession();
  if (session) headers.Authorization = `Bearer ${session.token}`;
  let res: Response;
  try {
    res = await fetch(`${base}${path}`, { headers });
  } catch {
    throw new ApiError(0, 'network_error', 'Cannot reach the server. Check your connection and try again.');
  }
  if (res.status === 401) {
    clearSession();
    onUnauthorized?.();
  }
  if (!res.ok) {
    const data = (await res.json().catch(() => null)) as { error?: { code?: string; message?: string } } | null;
    throw new ApiError(res.status, data?.error?.code ?? 'unknown_error', data?.error?.message ?? 'Could not open the PDF.');
  }
  const blob = await res.blob();
  if (blob.type && !blob.type.includes('pdf')) throw new ApiError(res.status, 'not_pdf', 'The server did not send a PDF.');
  return blob;
}
