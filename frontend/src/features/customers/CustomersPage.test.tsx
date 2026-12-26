import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import { describe, expect, it, vi } from 'vitest';
import customersFixture from '../../mocks/fixtures/customers_list_response.json';
import { json, renderApp, stubFetch } from '../../test/utils';
import { CustomersPage } from './CustomersPage';

const rowOf = async (name: string) => within((await screen.findByText(name)).closest('tr')!);

describe('CustomersPage', () => {
  it('renders customers with balances, phones, and passes axe', async () => {
    stubFetch(() => json(customersFixture));
    const { container } = renderApp(<CustomersPage />);
    const usman = await rowOf('Usman Raza (DEMO)');
    expect(usman.getByText('Shop')).toBeInTheDocument();
    expect(usman.getByText('Owes Rs 22,560')).toBeInTheDocument();
    const sana = await rowOf('Sana Iqbal (DEMO)');
    expect(sana.getByText('Not provided')).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('sends only documented filter parameters', async () => {
    stubFetch(() => json(customersFixture));
    renderApp(<CustomersPage />);
    await screen.findByText('Usman Raza (DEMO)');
    await userEvent.type(screen.getByLabelText(/Search name/), 'Usman');
    await userEvent.selectOptions(screen.getByLabelText('Type'), 'shop');
    await userEvent.selectOptions(screen.getByLabelText('Balance'), 'true');
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }));
    await screen.findByText('Usman Raza (DEMO)');
    const last = new URL(String(vi.mocked(fetch).mock.calls.at(-1)![0]), 'http://t').searchParams;
    expect([last.get('search'), last.get('customer_type'), last.get('has_balance'), last.get('page'), last.get('page_size')])
      .toEqual(['Usman', 'shop', 'true', '1', '20']);
  });

  it('shows empty and error states and retries', async () => {
    let calls = 0;
    stubFetch(() => (++calls === 1 ? json({ error: { code: 'x', message: 'Failed to load.' } }, 500) : json({ ...customersFixture, items: [], total: 0 })));
    renderApp(<CustomersPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Failed to load.');
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('No customers yet.')).toBeInTheDocument();
  });

  it('clears active filters from the filtered empty state', async () => {
    stubFetch((u) => (u.searchParams.get('search') ? json({ ...customersFixture, items: [], total: 0 }) : json(customersFixture)));
    renderApp(<CustomersPage />);
    expect(await screen.findByText('Usman Raza (DEMO)')).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Search name/), 'NoSuchCustomer');
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }));
    expect(await screen.findByText('No customers match these filters.')).toBeInTheDocument();
    const clearBtns = screen.getAllByRole('button', { name: 'Clear filters' });
    expect(clearBtns.length).toBe(2);
    await userEvent.click(clearBtns[1]);
    expect(await screen.findByText('Usman Raza (DEMO)')).toBeInTheDocument();
    expect(screen.getByLabelText(/Search name/)).toHaveValue('');
  });
});

