// Single source of truth for "mock or live". main.tsx and the on-screen badge both call this.
export type ApiMode = { kind: 'mock' | 'live'; label: string; warning?: string; notice?: string };
type Env = { DEV: boolean; VITE_ENABLE_MOCKS?: string; VITE_API_BASE_URL?: string; VITE_API_ENVIRONMENT?: string };

// One rule for the API base, used by both the HTTP client and the mode label: trims, drops trailing slashes, and treats empty as the default.
export function resolveApiBase(raw?: string): string {
  const v = (raw ?? '').trim().replace(/\/+$/, '');
  return v || '/api/v1';
}
export const apiBase = (): string => resolveApiBase(import.meta.env.VITE_API_BASE_URL);

export function resolveMode(env: Env): ApiMode {
  const wanted = env.VITE_ENABLE_MOCKS === 'true';
  if (wanted && env.DEV) return { kind: 'mock', label: 'Mock data (sample files, no server)' };
  const base = resolveApiBase(env.VITE_API_BASE_URL);
  const label = base.startsWith('http') ? 'Live API' : `Live API: this site (${base})`;
  return {
    kind: 'live',
    label,
    warning: wanted ? 'Mock mode was requested but mocks are disabled in production builds.' : undefined,
    // Set only by .env.live / TEST build: transparent, exhibition-friendly demo indicator.
    notice: env.VITE_API_ENVIRONMENT === 'test' ? 'ShopPilot Demo Environment' : undefined,
  };
}

export const apiMode = (): ApiMode => resolveMode(import.meta.env);
