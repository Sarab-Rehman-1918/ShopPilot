import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { Route, Routes } from 'react-router-dom';
import { json, renderApp, stubFetch } from '../../test/utils';
import { LoginPage } from './LoginPage';

const tree = <Routes><Route path="/login" element={<LoginPage />} /></Routes>;
async function submit() {
  renderApp(tree, '/login');
  await userEvent.type(screen.getByLabelText(/phone/i), '+923000000001');
  await userEvent.type(screen.getByLabelText('Password'), 'hunter2');
  await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  return screen.findByRole('alert');
}

describe('login diagnostics', () => {
  it('explains an HTML answer (no backend or mock) without echoing the body', async () => {
    stubFetch(() => new Response('<!doctype html><html>SECRET-PAGE</html>', { status: 200, headers: { 'Content-Type': 'text/html' } }));
    const a = await submit();
    expect(a).toHaveTextContent('not with API data');
    expect(a).toHaveTextContent('invalid_response');
    expect(a).not.toHaveTextContent('SECRET-PAGE');
  });
  it('explains an unreachable server', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch'); }));
    expect(await submit()).toHaveTextContent('Cannot reach the server');
  });
  it('shows server message, code and status for a 500', async () => {
    stubFetch(() => json({ error: { code: 'internal', message: 'Database offline.' } }, 500));
    const a = await submit();
    expect(a).toHaveTextContent('Database offline.');
    expect(a).toHaveTextContent('HTTP 500');
  });
  it('names the missing fields of a malformed answer but never values, token or password', async () => {
    stubFetch(() => json({ access_token: 'SECRET-TOKEN' }));
    const a = await submit();
    expect(a).toHaveTextContent('expires_in');
    expect(a).not.toHaveTextContent('SECRET-TOKEN');
    expect(a).not.toHaveTextContent('hunter2');
  });
  it('keeps the plain message for wrong credentials', async () => {
    stubFetch(() => json({ error: { code: 'not_logged_in', message: 'Not logged in or token expired' } }, 401));
    expect(await submit()).toHaveTextContent('Wrong phone or password.');
  });
});
