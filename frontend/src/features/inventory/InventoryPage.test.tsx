import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import { describe, expect, it } from 'vitest';
import categories from '../../mocks/fixtures/categories_list_response.json';
import products from '../../mocks/fixtures/products_list_response.json';
import { json, renderApp, stubFetch } from '../../test/utils';
import { InventoryPage } from './InventoryPage';

describe('InventoryPage', () => {
  it('shows each stock state distinctly and passes axe', async () => {
    stubFetch((u) => (u.pathname.endsWith('/categories') ? json(categories) : json(products)));
    const { container } = renderApp(<InventoryPage />);
    expect(await screen.findByText('Not counted yet', { selector: '.badge' })).toBeInTheDocument();
    expect(screen.getAllByText('Out of stock', { selector: '.badge' }).length).toBeGreaterThan(0);
    expect(screen.getByText('Not tracked')).toBeInTheDocument();
    expect(screen.getByText(/^Low: 2 left$/)).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });
  it('shows an empty state', async () => {
    stubFetch((u) => (u.pathname.endsWith('/categories') ? json(categories) : json({ ...products, items: [], total: 0 })));
    renderApp(<InventoryPage />);
    expect(await screen.findByText('No products yet.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Clear filters' })).toBeNull();
  });
  it('clears active filters from the filtered empty state', async () => {
    stubFetch((u) => {
      if (u.pathname.endsWith('/categories')) return json(categories);
      if (u.searchParams.get('search') || u.searchParams.get('stock_status')) {
        return json({ ...products, items: [], total: 0 });
      }
      return json(products);
    });
    renderApp(<InventoryPage />);
    expect(await screen.findByText('Alpha FN-100 Electric Fan')).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Search brand, model or name/), 'NoSuchItem');
    await userEvent.selectOptions(screen.getByLabelText('Stock'), 'low');
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }));
    expect(await screen.findByText('No products match these filters.')).toBeInTheDocument();
    const clearButtons = screen.getAllByRole('button', { name: 'Clear filters' });
    expect(clearButtons.length).toBe(2);
    await userEvent.click(clearButtons[1]);
    expect(await screen.findByText('Alpha FN-100 Electric Fan')).toBeInTheDocument();
    expect(screen.getByLabelText(/Search brand, model or name/)).toHaveValue('');
    expect(screen.getByLabelText('Category')).toHaveValue('');
    expect(screen.getByLabelText('Stock')).toHaveValue('');
  });
  it('shows an error and recovers on retry', async () => {
    let calls = 0;
    stubFetch((u) => {
      if (u.pathname.endsWith('/categories')) return json(categories);
      return ++calls === 1 ? json({ error: { code: 'x', message: 'Server problem.' } }, 500) : json(products);
    });
    renderApp(<InventoryPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Server problem.');
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Alpha FN-100 Electric Fan')).toBeInTheDocument();
  });
});
