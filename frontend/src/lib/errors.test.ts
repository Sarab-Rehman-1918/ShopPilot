import { describe, expect, it } from 'vitest';
import { ApiError } from '../api/http';
import { describeError } from './errors';

describe('describeError', () => {
  it('names the action for non-API errors', () => expect(describeError(new Error('boom'), 'sign in')).toBe('Something unexpected went wrong while trying to sign in. Please try again.'));
  it('adds code and status, and notes server problems', () => {
    const m = describeError(new ApiError(500, 'internal', 'Database offline.'));
    expect(m).toContain('The server had a problem.');
    expect(m).toContain('Database offline.');
    expect(m).toContain('(internal, HTTP 500)');
  });
  it('shortens very long server messages', () => expect(describeError(new ApiError(409, 'x', 'a'.repeat(500))).length).toBeLessThan(220));
});
