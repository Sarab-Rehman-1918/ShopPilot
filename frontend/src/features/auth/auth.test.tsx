import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import { describe, expect, it } from 'vitest';
import { Route, Routes } from 'react-router-dom';
import login from '../../mocks/fixtures/auth_login_response.json';
import me from '../../mocks/fixtures/auth_me_response.json';
import { json, renderApp, stubFetch } from '../../test/utils';
import { LoginPage } from './LoginPage';
import { RequireAuth } from './RequireAuth';
import { loadSession, saveSession } from './sessionStorageAdapter';

const tree = (
  <Routes>
    <Route path="/login" element={<LoginPage />} />
    <Route element={<RequireAuth />}><Route path="/orders" element={<p>Orders page</p>} /></Route>
  </Routes>
);
const err401 = { error: { code: 'not_logged_in', message: 'Not logged in or token expired' } };

describe('auth', () => {
  it('has no obvious accessibility violations on the login form', async () => {
    const { container } = renderApp(tree, '/login');
    expect(await axe(container)).toHaveNoViolations();
  });
  it('redirects anonymous visitors to sign in', async () => {
    renderApp(tree, '/orders');
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
  });
  it('shows a plain message for wrong credentials and stores no session', async () => {
    stubFetch(() => json(err401, 401));
    renderApp(tree, '/login');
    await userEvent.type(screen.getByLabelText(/phone/i), '+923000000001');
    await userEvent.type(screen.getByLabelText('Password'), 'bad');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong phone or password.');
    expect(loadSession()).toBeNull();
  });
  it('signs in, stores the session, and goes to the protected page', async () => {
    stubFetch(() => json(login));
    renderApp(tree, '/login');
    await userEvent.type(screen.getByLabelText(/phone/i), '+923000000001');
    await userEvent.type(screen.getByLabelText('Password'), 'demo-password');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('Orders page')).toBeInTheDocument();
    expect(loadSession()).not.toBeNull();
  });
  it('restores a stored session through /auth/me', async () => {
    saveSession('t', 600);
    stubFetch(() => json(me));
    renderApp(tree, '/orders');
    expect(await screen.findByText('Orders page')).toBeInTheDocument();
  });
  it('clears a rejected stored session and shows sign in', async () => {
    saveSession('t', 600);
    stubFetch(() => json(err401, 401));
    renderApp(tree, '/orders');
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    await waitFor(() => expect(loadSession()).toBeNull());
  });
  it('toggles password visibility accessibly', async () => {
    renderApp(tree, '/login');
    const pw = screen.getByLabelText('Password');
    expect(pw).toHaveAttribute('type', 'password');
    const toggle = screen.getByRole('button', { name: 'Show password' });
    expect(toggle).toHaveAttribute('aria-pressed', 'false');
    await userEvent.click(toggle);
    expect(pw).toHaveAttribute('type', 'text');
    expect(screen.getByRole('button', { name: 'Hide password' })).toHaveAttribute('aria-pressed', 'true');
  });
});
