import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import { describe, expect, it, vi } from 'vitest';
import billsFixture from '../../mocks/fixtures/bills_list_response.json';
import me from '../../mocks/fixtures/auth_me_response.json';
import { saveSession } from '../auth/sessionStorageAdapter';
import { json, renderApp, stubFetch } from '../../test/utils';
import { OrdersPage } from './OrdersPage';

// Sample bill 2 is confirmed but, in the file, already delivered: flip it so the action is available.
const make = (delivered: boolean) => ({ ...billsFixture, items: billsFixture.items.map((b) => (b.id === 2 ? { ...b, is_delivered: delivered } : b)) });
const rowOf = async (name: string) => within((await screen.findByText(name)).closest('tr')!);

describe('OrdersPage', () => {
  it('shows bill status, payment and delivery as separate badges', async () => {
    stubFetch(() => json(make(false)));
    renderApp(<OrdersPage />);
    const r = await rowOf('Usman Raza (DEMO)');
    expect(r.getByText('Confirmed')).toBeInTheDocument();
    expect(r.getByText('Unpaid')).toBeInTheDocument();
    expect(r.getByText('Not delivered')).toBeInTheDocument();
    const draft = await rowOf('Sana Iqbal (DEMO)');
    expect(draft.getByText('Needs review')).toBeInTheDocument();
    expect(draft.getByText('Not applicable')).toBeInTheDocument();
    expect(draft.queryByText(/\(due /)).toBeNull();
    expect(draft.queryByRole('button', { name: /Mark delivered/ })).toBeNull();
  });
  it('hides due amount on draft and expired bills while preserving it on confirmed bills', async () => {
    const expiredBill = { ...billsFixture.items[0], id: 99, status: 'expired' as const, payment_status: null, total: 75200, due: 75200, customer: { id: 9, name: 'Expired Buyer', phone: null } };
    stubFetch(() => json({ ...billsFixture, items: [...make(false).items, expiredBill], total: 4 }));
    renderApp(<OrdersPage />);
    const confirmed = await rowOf('Usman Raza (DEMO)');
    expect(confirmed.getByText(/\(due Rs/)).toBeInTheDocument();
    const draft = await rowOf('Sana Iqbal (DEMO)');
    expect(draft.getByText('Not applicable')).toBeInTheDocument();
    expect(draft.queryByText(/\(due /)).toBeNull();
    const expired = await rowOf('Expired Buyer');
    expect(expired.getByText('Rs 75,200')).toBeInTheDocument();
    expect(expired.getByText('Not applicable')).toBeInTheDocument();
    expect(expired.queryByText(/\(due /)).toBeNull();
  });
  it('shows Customer and Customer Contact as separate columns with fallback when missing', async () => {
    const noCustomerBill = { ...billsFixture.items[0], id: 100, bill_no: 100, customer: null };
    stubFetch(() => json({ ...billsFixture, items: [...make(false).items, noCustomerBill], total: 4 }));
    renderApp(<OrdersPage />);
    const table = await screen.findByRole('table', { name: 'Bills' });
    expect(within(table).getByRole('columnheader', { name: 'Customer' })).toBeInTheDocument();
    expect(within(table).getByRole('columnheader', { name: 'Customer Contact' })).toBeInTheDocument();

    const usman = await rowOf('Usman Raza (DEMO)');
    expect(usman.getByText('+923000000102')).toBeInTheDocument();

    const bilal = await rowOf('Bilal Ahmed (DEMO)');
    expect(bilal.getByText('+923000000101')).toBeInTheDocument();

    const sana = await rowOf('Sana Iqbal (DEMO)');
    expect(sana.getByText('Not provided')).toBeInTheDocument();

    const noCust = await rowOf('No customer');
    expect(noCust.getByText('Not provided')).toBeInTheDocument();
  });
  it('sends only documented filter parameters', async () => {
    stubFetch(() => json(make(false)));
    renderApp(<OrdersPage />);
    await screen.findByText('Usman Raza (DEMO)');
    await userEvent.selectOptions(screen.getByLabelText('Bill status'), 'confirmed');
    await userEvent.selectOptions(screen.getByLabelText('Delivery'), 'false');
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }));
    await screen.findByText('Usman Raza (DEMO)');
    const last = new URL(String(vi.mocked(fetch).mock.calls.at(-1)![0]), 'http://t').searchParams;
    expect([last.get('status'), last.get('delivered'), last.get('page'), last.get('page_size')]).toEqual(['confirmed', 'false', '1', '20']);
  });
  it('marks delivered, announces it, and refreshes the list', async () => {
    let delivered = false;
    stubFetch((_u, init) => {
      if (init?.method === 'POST') { delivered = true; return json({}); }
      return json(make(delivered));
    });
    renderApp(<OrdersPage />);
    await userEvent.click(await screen.findByRole('button', { name: /Mark delivered for bill 2/ }));
    expect(await screen.findByText('Bill 2 marked delivered.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Mark delivered/ })).toBeNull();
  });
  it('shows the server message when delivery is refused', async () => {
    stubFetch((_u, init) => (init?.method === 'POST' ? json({ error: { code: 'x', message: 'This bill cannot be marked delivered.' } }, 409) : json(make(false))));
    renderApp(<OrdersPage />);
    await userEvent.click(await screen.findByRole('button', { name: /Mark delivered for bill 2/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('This bill cannot be marked delivered.');
    expect(screen.getByRole('button', { name: /Mark delivered for bill 2/ })).toBeEnabled();
  });
  it('fetches the PDF with the bearer token and opens it as a blob', async () => {
    saveSession('tok', 600);
    const win = { location: { href: '' }, close: vi.fn(), opener: {} as unknown };
    vi.spyOn(window, 'open').mockReturnValue(win as unknown as Window);
    const createUrl = vi.fn(() => 'blob:pdf');
    const origCreateUrl = URL.createObjectURL;
    URL.createObjectURL = createUrl;
    let auth: unknown;
    try {
      stubFetch((u, init) => {
        if (u.pathname.endsWith('/auth/me')) return json(me);
        if (u.pathname.endsWith('/pdf')) {
          auth = (init?.headers as Record<string, string>).Authorization;
          return new Response('%PDF-1.1', { status: 200, headers: { 'Content-Type': 'application/pdf' } });
        }
        return json(make(true));
      });
      renderApp(<OrdersPage />);
      await userEvent.click(await screen.findByRole('button', { name: 'Open PDF for bill 1' }));
      await vi.waitFor(() => expect(win.location.href).toBe('blob:pdf'));
      expect(auth).toBe('Bearer tok');
      expect(win.opener).toBeNull();
      expect(createUrl).toHaveBeenCalledTimes(1);
      const createdBlob = (createUrl.mock.calls as unknown[][])[0][0] as Blob;
      expect(createdBlob.type).toBe('application/pdf');
      expect(createdBlob.size).toBe(8);
    } finally {
      URL.createObjectURL = origCreateUrl;
    }
  });
  it('shows an error when the PDF is unavailable and closes the blank window', async () => {
    const win = { location: { href: '' }, close: vi.fn(), opener: {} };
    vi.spyOn(window, 'open').mockReturnValue(win as unknown as Window);
    stubFetch((u) => (u.pathname.endsWith('/pdf') ? json({ error: { code: 'not_found', message: 'Not found in your shop' } }, 404) : json(make(true))));
    renderApp(<OrdersPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Open PDF for bill 1' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Not found in your shop');
    expect(win.close).toHaveBeenCalled();
  });
  it('rejects non-PDF content and closes the blank window', async () => {
    const win = { location: { href: '' }, close: vi.fn(), opener: {} };
    vi.spyOn(window, 'open').mockReturnValue(win as unknown as Window);
    stubFetch((u) => (u.pathname.endsWith('/pdf') ? new Response('<html>not a pdf</html>', { status: 200, headers: { 'Content-Type': 'text/html' } }) : json(make(true))));
    renderApp(<OrdersPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Open PDF for bill 1' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The server did not send a PDF.');
    expect(win.close).toHaveBeenCalled();
  });
  it('falls back to a download link when the popup is blocked', async () => {
    vi.spyOn(window, 'open').mockReturnValue(null);
    const origCreateUrl = URL.createObjectURL;
    const origRevokeUrl = URL.revokeObjectURL;
    URL.createObjectURL = vi.fn(() => 'blob:fallback');
    URL.revokeObjectURL = vi.fn();
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    try {
      stubFetch((u) => (u.pathname.endsWith('/pdf') ? new Response('%PDF-1.1', { status: 200, headers: { 'Content-Type': 'application/pdf' } }) : json(make(true))));
      renderApp(<OrdersPage />);
      await userEvent.click(await screen.findByRole('button', { name: 'Open PDF for bill 1' }));
      await vi.waitFor(() => expect(clickSpy).toHaveBeenCalled());
      expect(clickSpy.mock.instances[0]).toHaveAttribute('href', 'blob:fallback');
      expect(clickSpy.mock.instances[0]).toHaveAttribute('download', 'bill-1.pdf');
    } finally {
      URL.createObjectURL = origCreateUrl;
      URL.revokeObjectURL = origRevokeUrl;
    }
  });
  it('shows empty and error states, and passes axe', async () => {
    stubFetch(() => json({ ...billsFixture, items: [], total: 0 }));
    const { container, unmount } = renderApp(<OrdersPage />);
    expect(await screen.findByText('No orders yet.')).toBeInTheDocument();
    unmount();
    stubFetch(() => json(make(false)));
    const r = renderApp(<OrdersPage />);
    await screen.findByText('Usman Raza (DEMO)');
    expect(await axe(r.container)).toHaveNoViolations();
    expect(container).toBeDefined();
  });
  it('recovers from a list error with Try again', async () => {
    let n = 0;
    stubFetch(() => (++n === 1 ? json({ error: { code: 'x', message: 'Server problem.' } }, 500) : json(make(false))));
    renderApp(<OrdersPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Server problem.');
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Usman Raza (DEMO)')).toBeInTheDocument();
  });
  it('clears active filters from the filtered empty state', async () => {
    stubFetch((u) => {
      const status = new URL(u.toString(), 'http://t').searchParams.get('status');
      return status === 'cancelled' ? json({ ...billsFixture, items: [], total: 0 }) : json(make(false));
    });
    renderApp(<OrdersPage />);
    await screen.findByText('Usman Raza (DEMO)');
    await userEvent.selectOptions(screen.getByLabelText('Bill status'), 'cancelled');
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }));
    expect(await screen.findByText('No orders match these filters.')).toBeInTheDocument();
    const clearButtons = screen.getAllByRole('button', { name: 'Clear filters' });
    await userEvent.click(clearButtons[clearButtons.length - 1]);
    expect(await screen.findByText('Usman Raza (DEMO)')).toBeInTheDocument();
    expect(screen.getByLabelText('Bill status')).toHaveValue('');
  });
  it('refreshes orders manually and picks up newly arrived bills', async () => {
    let calls = 0;
    stubFetch(() => {
      calls += 1;
      const base = make(false);
      if (calls === 1) return json(base);
      return json({
        ...base,
        total: base.total + 1,
        items: [
          ...base.items,
          { ...base.items[0], id: 99, bill_no: 99, customer: { id: 99, name: 'New WhatsApp Buyer', phone: '+923000000999' } },
        ],
      });
    });
    renderApp(<OrdersPage />);
    expect(await screen.findByText('Usman Raza (DEMO)')).toBeInTheDocument();
    expect(screen.queryByText('New WhatsApp Buyer')).toBeNull();

    await userEvent.click(screen.getByRole('button', { name: 'Refresh orders' }));
    expect(await screen.findByText('New WhatsApp Buyer')).toBeInTheDocument();
    expect(calls).toBe(2);
  });
});
