import { describe, expect, it } from 'vitest';

describe('fixtures', () => {
  it('contains all 60 sample files from the handover', () => {
    const files = import.meta.glob('./fixtures/*.json', { eager: true });
    expect(Object.keys(files)).toHaveLength(60);
  });
});
