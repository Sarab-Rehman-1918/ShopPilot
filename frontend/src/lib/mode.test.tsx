import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ModeBadge } from '../components/ModeBadge';
import { resolveMode } from './mode';

describe('API mode', () => {
  it('is mock only when explicitly "true" in development', () => {
    expect(resolveMode({ DEV: true, VITE_ENABLE_MOCKS: 'true' }).kind).toBe('mock');
    expect(resolveMode({ DEV: true, VITE_ENABLE_MOCKS: 'false' }).kind).toBe('live');
    expect(resolveMode({ DEV: true }).kind).toBe('live');
  });
  it('never enables mocks in a production build and says so', () => {
    const m = resolveMode({ DEV: false, VITE_ENABLE_MOCKS: 'true' });
    expect(m.kind).toBe('live');
    expect(m.warning).toMatch(/production/);
  });
  it('shows the live host', () => expect(resolveMode({ DEV: true, VITE_API_BASE_URL: 'https://api.example.test/api/v1' }).label).toBe('Live API: api.example.test'));
  it('renders a visible text label for each mode', () => {
    render(<ModeBadge mode={resolveMode({ DEV: true, VITE_ENABLE_MOCKS: 'true' })} />);
    expect(screen.getByText(/Mock data/)).toBeInTheDocument();
  });
});
