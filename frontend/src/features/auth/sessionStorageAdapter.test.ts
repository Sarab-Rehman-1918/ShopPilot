import { beforeEach, describe, expect, it } from 'vitest';
import { clearSession, loadSession, saveSession } from './sessionStorageAdapter';

describe('session adapter', () => {
  beforeEach(() => window.sessionStorage.clear());

  it('round-trips a valid session', () => {
    saveSession('abc', 60, 1000);
    expect(loadSession(2000)?.token).toBe('abc');
  });
  it('drops an expired session', () => {
    saveSession('abc', 1, 1000);
    expect(loadSession(5000)).toBeNull();
    expect(window.sessionStorage.length).toBe(0);
  });
  it('drops corrupt data', () => {
    window.sessionStorage.setItem('shoppilot.session', '{nope');
    expect(loadSession()).toBeNull();
    expect(window.sessionStorage.length).toBe(0);
  });
  it('clears', () => {
    saveSession('abc', 60);
    clearSession();
    expect(loadSession()).toBeNull();
  });
});
