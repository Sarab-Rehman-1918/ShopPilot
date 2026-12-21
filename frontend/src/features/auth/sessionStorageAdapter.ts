// Only file that touches the token store. sessionStorage survives a refresh but not a closed tab.
// It does NOT protect against XSS: never render untrusted HTML, never log or display the token.
import { z } from 'zod';

const KEY = 'shoppilot.session';
const schema = z.object({ token: z.string().min(1), expiresAt: z.number() });
export type Session = z.infer<typeof schema>;

function store(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function saveSession(token: string, expiresInSeconds: number, now = Date.now()): void {
  store()?.setItem(KEY, JSON.stringify({ token, expiresAt: now + expiresInSeconds * 1000 }));
}

export function loadSession(now = Date.now()): Session | null {
  const s = store();
  const raw = s?.getItem(KEY);
  if (!s || !raw) return null;
  try {
    const parsed = schema.parse(JSON.parse(raw));
    if (parsed.expiresAt <= now) throw new Error('expired');
    return parsed;
  } catch {
    s.removeItem(KEY);
    return null;
  }
}

export function clearSession(): void {
  store()?.removeItem(KEY);
}
