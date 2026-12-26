import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes } from 'react-router-dom';
import { axe } from 'vitest-axe';
import { describe, expect, it } from 'vitest';
import customerCreate from '../../mocks/fixtures/customer_create_response.json';
import { json, renderApp, stubFetch } from '../../test/utils';
import { CustomerCreatePage } from './CustomerCreatePage';

const routes = (
  <Routes>
    <Route path="/customers/new" element={<CustomerCreatePage />} />
    <Route path="/customers/:id" element={<p>Customer detail</p>} />
  </Routes>
);

describe('CustomerCreatePage', () => {
  it('requires name, keeps consent unchecked by default, submits, and passes axe', async () => {
    let sentBody: Record<string, unknown> | null = null;
    stubFetch((_u, init) => {
      if (init?.method === 'POST') {
        sentBody = JSON.parse(String(init.body)) as Record<string, unknown>;
        return json(customerCreate, 201);
      }
      return json({});
    });
    const { container } = renderApp(routes, '/customers/new');
    const consentBox = screen.getByLabelText(/WhatsApp bills/);
    expect(consentBox).not.toBeChecked();
    expect(await axe(container)).toHaveNoViolations();

    await userEvent.click(screen.getByRole('button', { name: 'Save customer' }));
    expect(await screen.findByText('Enter the customer name.')).toBeInTheDocument();
    expect(sentBody).toBeNull();

    await userEvent.type(screen.getByLabelText(/Name/), 'Kamran Ali (DEMO)');
    await userEvent.type(screen.getByLabelText(/Phone/), '+923000000104');
    await userEvent.type(screen.getByLabelText(/Area/), 'Gulberg');
    await userEvent.click(consentBox);
    await userEvent.click(screen.getByRole('button', { name: 'Save customer' }));

    await waitFor(() => expect(screen.getByText('Customer detail')).toBeInTheDocument());
    expect(sentBody).toEqual({
      name: 'Kamran Ali (DEMO)',
      customer_type: 'regular',
      phone: '+923000000104',
      area: 'Gulberg',
      consent: { status: 'opted_in', method: 'dashboard' },
    });
  });

  it('omits consent when shopkeeper leaves checkbox unchecked', async () => {
    let sentBody: Record<string, unknown> | null = null;
    stubFetch((_u, init) => {
      sentBody = JSON.parse(String(init?.body)) as Record<string, unknown>;
      return json(customerCreate, 201);
    });
    renderApp(routes, '/customers/new');
    await userEvent.type(screen.getByLabelText(/Name/), 'Walk-in Buyer');
    await userEvent.click(screen.getByRole('button', { name: 'Save customer' }));
    await waitFor(() => expect(screen.getByText('Customer detail')).toBeInTheDocument());
    expect(sentBody).not.toHaveProperty('consent');
  });

  it('blocks WhatsApp consent when phone number is blank', async () => {
    let called = false;
    stubFetch(() => { called = true; return json(customerCreate, 201); });
    renderApp(routes, '/customers/new');
    await userEvent.type(screen.getByLabelText(/Name/), 'No Phone Customer');
    await userEvent.click(screen.getByLabelText(/WhatsApp bills/));
    await userEvent.click(screen.getByRole('button', { name: 'Save customer' }));
    expect(await screen.findByText('A customer needs a phone number before WhatsApp consent.')).toBeInTheDocument();
    expect(called).toBe(false);
  });
});

