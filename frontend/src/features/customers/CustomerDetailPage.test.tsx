import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes } from 'react-router-dom';
import { axe } from 'vitest-axe';
import { describe, expect, it, vi } from 'vitest';
import customerGet from '../../mocks/fixtures/customer_get_response.json';
import khataFixture from '../../mocks/fixtures/customer_khata_response.json';
import reminderFixture from '../../mocks/fixtures/customer_reminder_link_response.json';
import { json, renderApp, stubFetch } from '../../test/utils';
import { CustomerDetailPage } from './CustomerDetailPage';

const routes = (
  <Routes>
    <Route path="/customers/:id" element={<CustomerDetailPage />} />
  </Routes>
);

describe('CustomerDetailPage', () => {
  it('shows customer details, khata ledger, and passes axe', async () => {
    stubFetch((u) => (u.pathname.endsWith('/khata') ? json(khataFixture) : json({ ...customerGet, id: 1, balance: 0, consent: { status: 'opted_in', method: 'contact_card', recorded_at: '2026-12-01T10:00:00+05:00' } })));
    const { container } = renderApp(routes, '/customers/1');
    expect(await screen.findByText('Bill 1')).toBeInTheDocument();
    expect(screen.getByText('Opted in (contact card)')).toBeInTheDocument();
    expect(screen.queryByText('opted_in (contact_card)')).toBeNull();
    expect(screen.getByText('Payment by bank_transfer')).toBeInTheDocument();
    expect(screen.getByText('Disabled: this customer does not owe a balance.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Send reminder on WhatsApp' })).toBeDisabled();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('disables WhatsApp reminder with a reason when customer has no phone', async () => {
    stubFetch((u) => (u.pathname.endsWith('/khata') ? json({ ...khataFixture, entries: [] }) : json({ ...customerGet, id: 3, phone: null, balance: 5000 })));
    renderApp(routes, '/customers/3');
    expect(await screen.findByText('Disabled: this customer has no phone number on file.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Send reminder on WhatsApp' })).toBeDisabled();
  });

  it('opens the exact server-built WhatsApp link on tap and renders the message text', async () => {
    const win = { location: { href: '' }, close: vi.fn(), opener: {} as unknown };
    vi.spyOn(window, 'open').mockReturnValue(win as unknown as Window);
    stubFetch((u) => {
      if (u.pathname.endsWith('/reminder-link')) return json(reminderFixture);
      if (u.pathname.endsWith('/khata')) return json({ ...khataFixture, customer: { id: 2, name: customerGet.name, phone: customerGet.phone }, balance: 22560 });
      return json(customerGet);
    });
    renderApp(routes, '/customers/2');
    await userEvent.click(await screen.findByRole('button', { name: 'Send reminder on WhatsApp' }));
    await vi.waitFor(() => expect(win.location.href).toBe(reminderFixture.wa_me_link));
    expect(win.opener).toBeNull();
    expect(await screen.findByText(reminderFixture.text)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open in WhatsApp' })).toHaveAttribute('href', reminderFixture.wa_me_link);
  });

  it('closes popup and shows error if reminder-link returns 409', async () => {
    const win = { location: { href: '' }, close: vi.fn(), opener: {} as unknown };
    vi.spyOn(window, 'open').mockReturnValue(win as unknown as Window);
    stubFetch((u) => {
      if (u.pathname.endsWith('/reminder-link')) return json({ error: { code: 'conflict', message: 'Reminder blocked.' } }, 409);
      if (u.pathname.endsWith('/khata')) return json(khataFixture);
      return json(customerGet);
    });
    renderApp(routes, '/customers/2');
    await userEvent.click(await screen.findByRole('button', { name: 'Send reminder on WhatsApp' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Reminder blocked.');
    expect(win.close).toHaveBeenCalled();
  });

  it('blocks a reversed khata date range before querying', async () => {
    const khataCalls: string[] = [];
    stubFetch((u) => {
      if (u.pathname.endsWith('/khata')) {
        khataCalls.push(u.search);
        return json(khataFixture);
      }
      return json(customerGet);
    });
    renderApp(routes, '/customers/2');
    await screen.findByText('Bill 1');
    const before = khataCalls.length;
    await userEvent.type(screen.getByLabelText('From date'), '2026-12-20');
    await userEvent.type(screen.getByLabelText('To date'), '2026-12-10');
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The From date must be on or before the To date.');
    expect(khataCalls.length).toBe(before);
  });
});

