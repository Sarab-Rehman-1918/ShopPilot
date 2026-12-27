import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ModeBadge } from '../components/ModeBadge';
import liveExample from '../../.env.live.example?raw';
import mockEnv from '../../.env.mock?raw';
import gitignore from '../../.gitignore?raw';
import pkg from '../../package.json';
import { resolveApiBase, resolveMode } from './mode';

const CONFIRMED = 'https://shoppilot-bdh2dxd8d0h6enft.uaenorth-01.azurewebsites.net/api/v1';
const parseEnv = (t: string): Record<string, string> =>
  Object.fromEntries(t.split(/\r?\n/).filter((l) => l.trim() && !l.trim().startsWith('#')).map((l) => { const i = l.indexOf('='); return [l.slice(0, i).trim(), l.slice(i + 1).trim()]; }));
const modeFor = (text: string, DEV = true) => resolveMode({ DEV, ...parseEnv(text) } as Parameters<typeof resolveMode>[0]);
// Optional: only present on a machine that has created .env.live (Git ignores it).
const local = import.meta.glob('../../.env.live', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;

describe('live configuration files', () => {
  it('the committed example has exactly the safe settings', () => {
    expect(parseEnv(liveExample)).toEqual({ VITE_API_BASE_URL: CONFIRMED, VITE_ENABLE_MOCKS: 'false', VITE_API_ENVIRONMENT: 'test' });
  });
  it('contains no credential-like keys or values', () => {
    for (const k of Object.keys(parseEnv(liveExample))) expect(k).toMatch(/^VITE_/);
    expect(Object.keys(parseEnv(liveExample)).join(' ')).not.toMatch(/PASS|SECRET|TOKEN|LOGIN|PHONE|KEY/i);
    expect(liveExample).not.toMatch(/demo-password|0300|\+9230/);
  });
  it('a local .env.live, when present, matches the safe example', () => {
    for (const text of Object.values(local)) expect(parseEnv(text)).toEqual(parseEnv(liveExample));
  });
  it('.env.mock is preserved exactly', () => {
    expect(mockEnv).toBe('# Used by `npm run dev:mock` only. Sample data, no server. Safe to commit (no secrets).\nVITE_ENABLE_MOCKS=true\nVITE_API_BASE_URL=/api/v1\n');
  });
});

describe('scripts and Git rules', () => {
  it('selects each mode through a Vite --mode flag', () => {
    expect(pkg.scripts['dev:live']).toBe('vite --mode live --port 5173 --strictPort');
    expect(pkg.scripts['dev:mock']).toBe('npm run mocks:init && vite --mode mock');
    expect(pkg.scripts.dev).toBe('vite');
    expect(pkg.scripts.build).toContain('check-no-mocks');
  });
  it('ignores .env.live but not the example or .env.mock', () => {
    const lines = gitignore.split(/\r?\n/).map((l) => l.trim());
    expect(lines).toContain('.env.live');
    expect(lines).toContain('.env');
    expect(lines).not.toContain('.env.live.example');
    expect(lines).not.toContain('.env.mock');
    expect(lines.filter((l) => /^\.env[.*]*$/.test(l) && l !== '.env')).toEqual([]);
  });
});

describe('mode selection from the env files', () => {
  it('.env.live gives live mode against the test server with a demo environment indicator', () => {
    const m = modeFor(liveExample);
    expect(m.kind).toBe('live');
    expect(m.label).toBe('Live API');
    expect(m.notice).toBe('ShopPilot Demo Environment');
  });
  it('.env.mock gives mock mode with no test-server notice', () => {
    const m = modeFor(mockEnv);
    expect(m.kind).toBe('mock');
    expect(m.notice).toBeUndefined();
  });
  it('a production build never uses mocks even if asked', () => {
    expect(modeFor(mockEnv, false).kind).toBe('live');
  });
  it('shows no test-server notice unless the environment is marked test', () => {
    expect(resolveMode({ DEV: true, VITE_API_BASE_URL: CONFIRMED }).notice).toBeUndefined();
  });
});

describe('API base rule', () => {
  it('uses one rule for empty, spaced and trailing-slash values', () => {
    expect(resolveApiBase(undefined)).toBe('/api/v1');
    expect(resolveApiBase('')).toBe('/api/v1');
    expect(resolveApiBase('   ')).toBe('/api/v1');
    expect(resolveApiBase('/api/v1/')).toBe('/api/v1');
    expect(resolveApiBase(` ${CONFIRMED}/// `)).toBe(CONFIRMED);
  });
  it('labels an empty base the same way the client will use it', () => {
    expect(resolveMode({ DEV: true, VITE_API_BASE_URL: '' }).label).toBe('Live API: this site (/api/v1)');
  });
});

describe('ModeBadge warning', () => {
  it('shows the demo environment indicator without exposing the technical hostname', () => {
    render(<ModeBadge mode={modeFor(liveExample)} />);
    const badge = screen.getByText('ShopPilot Demo Environment');
    expect(badge).toBeVisible();
    expect(badge).toHaveAttribute('title', 'Connected to the shared test server with demo data, not production.');
    expect(screen.queryByText(/azurewebsites\.net/)).toBeNull();
  });
  it('does not show it in mock mode', () => {
    render(<ModeBadge mode={modeFor(mockEnv)} />);
    expect(screen.getByText(/Mock data/)).toBeInTheDocument();
    expect(screen.queryByText(/Demo Environment/)).toBeNull();
  });
});
