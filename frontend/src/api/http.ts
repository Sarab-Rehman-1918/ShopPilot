// Single HTTP entry point. Paths come from API_INTEGRATION.md only. Never log the token.
import { apiBase } from '../lib/mode';
import { clearSession, loadSession } from '../features/auth/sessionStorageAdapter';

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message);
  }
}

export type ValidationFieldError = {
  field: string;
  code?: string;
  message: string;
};

const LOC_PREFIXES = new Set(['body', 'query', 'path', 'header']);

function formatLoc(loc: unknown): string {
  if (!Array.isArray(loc)) return '';
  let out = '';
  for (const part of loc) {
    if (typeof part === 'string' && LOC_PREFIXES.has(part)) continue;
    if (typeof part === 'number') out += `[${part}]`;
    else if (typeof part === 'string' && part.trim()) out += out ? `.${part}` : part;
  }
  return out;
}

function summarizeFields(fields: ValidationFieldError[]): string {
  return fields
    .map((f) => (f.field && f.message ? `${f.field}: ${f.message}` : f.message || f.field))
    .filter(Boolean)
    .join('; ');
}

function sanitizeBackendFields(raw: unknown): ValidationFieldError[] {
  if (!Array.isArray(raw)) return [];
  const out: ValidationFieldError[] = [];
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue;
    const obj = item as Record<string, unknown>;
    const field = typeof obj.field === 'string' ? obj.field.trim() : '';
    const message = typeof obj.message === 'string' ? obj.message.trim() : '';
    const code = typeof obj.code === 'string' ? obj.code.trim() : undefined;
    if (field || message) out.push(code ? { field, code, message } : { field, message });
  }
  return out;
}

function sanitizeFastApiDetail(raw: unknown): ValidationFieldError[] {
  if (!Array.isArray(raw)) return [];
  const out: ValidationFieldError[] = [];
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue;
    const obj = item as Record<string, unknown>;
    // Explicitly ignore `input` and `ctx` so submitted values are never stored, displayed, or logged (DEC-033).
    const field = formatLoc(obj.loc);
    const message = typeof obj.msg === 'string' ? obj.msg.trim() : '';
    const code = typeof obj.type === 'string' ? obj.type.trim() : undefined;
    if (field || message) out.push(code ? { field, code, message } : { field, message });
  }
  return out;
}

// Parses both ShopPilot's {error:{code,message,details:{fields}}} and FastAPI's {detail:[...]} fallback (DEC-033).
export function parseApiError(
  status: number,
  data: unknown,
  fallbackMessage = `The server returned an error (HTTP ${status}).`,
): ApiError {
  if (data && typeof data === 'object') {
    const body = data as Record<string, unknown>;
    if (body.error && typeof body.error === 'object') {
      const e = body.error as Record<string, unknown>;
      const code = typeof e.code === 'string' && e.code.trim() ? e.code : 'unknown_error';
      const baseMsg = typeof e.message === 'string' && e.message.trim() ? e.message.trim() : fallbackMessage;
      const detailsObj = e.details && typeof e.details === 'object' ? (e.details as Record<string, unknown>) : null;
      const fields = detailsObj ? sanitizeBackendFields(detailsObj.fields) : [];
      if (fields.length > 0) {
        return new ApiError(status, code, summarizeFields(fields), { fields });
      }
      return new ApiError(status, code, baseMsg, e.details);
    }

    const detailFields = sanitizeFastApiDetail(body.detail);
    if (detailFields.length > 0) {
      return new ApiError(status, status === 422 ? 'invalid_data' : 'validation_error', summarizeFields(detailFields), {
        fields: detailFields,
      });
    }
  }
  return new ApiError(status, 'unknown_error', fallbackMessage);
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
    throw parseApiError(res.status, data);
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
    const data = await res.json().catch(() => null);
    throw parseApiError(res.status, data, 'Could not open the PDF.');
  }
  const blob = await res.blob();
  if (blob.type && !blob.type.includes('pdf')) throw new ApiError(res.status, 'not_pdf', 'The server did not send a PDF.');
  return blob;
}
