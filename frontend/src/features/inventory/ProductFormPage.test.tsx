import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes } from 'react-router-dom';
import { axe } from 'vitest-axe';
import { describe, expect, it } from 'vitest';
import brands from '../../mocks/fixtures/brands_list_response.json';
import categories from '../../mocks/fixtures/categories_list_response.json';
import productCreate from '../../mocks/fixtures/product_create_response.json';
import productGet from '../../mocks/fixtures/product_get_response.json';
import productPatch from '../../mocks/fixtures/product_patch_response.json';
import { json, renderApp, stubFetch } from '../../test/utils';
import { ProductFormPage } from './ProductFormPage';

const routes = (
  <Routes>
    <Route path="/inventory" element={<p>Inventory list</p>} />
    <Route path="/inventory/new" element={<ProductFormPage />} />
    <Route path="/inventory/:id/edit" element={<ProductFormPage />} />
  </Routes>
);

describe('ProductFormPage', () => {
  it('blocks bad prices and missing fields, submits valid product, and passes axe', async () => {
    let sentBody: Record<string, unknown> | null = null;
    stubFetch((u, init) => {
      if (u.pathname.endsWith('/categories')) return json(categories);
      if (u.pathname.endsWith('/brands')) return json(brands);
      if (u.pathname.endsWith('/products') && init?.method === 'POST') {
        sentBody = JSON.parse(String(init.body)) as Record<string, unknown>;
        return json(productCreate, 201);
      }
      return json({});
    });
    const { container } = renderApp(routes, '/inventory/new');
    expect(await screen.findByLabelText(/Category/)).toBeInTheDocument();
    expect(screen.getByText(/Stock cannot be set when adding a product/)).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();

    // Submit empty / bad price
    await userEvent.type(screen.getByLabelText(/Retail price/), '0');
    await userEvent.click(screen.getByRole('button', { name: 'Save product' }));
    expect(await screen.findByText('Enter a retail price greater than 0.')).toBeInTheDocument();
    expect(screen.getByText('Select a category.')).toBeInTheDocument();
    expect(sentBody).toBeNull();

    // Fill valid values (Air Conditioner defaults unit to 'set' and track_serial to true)
    await userEvent.selectOptions(screen.getByLabelText(/Category/), '1');
    expect(screen.getByLabelText(/Unit/)).toHaveValue('set');
    await userEvent.selectOptions(screen.getByLabelText(/Brand/), '1');
    await userEvent.type(screen.getByLabelText(/Model/), 'AC-12INV');
    await userEvent.type(screen.getByLabelText(/Display name/), 'Alpha AC-12INV Inverter AC 1 Ton');
    await userEvent.clear(screen.getByLabelText(/Retail price/));
    await userEvent.type(screen.getByLabelText(/Retail price/), '120000');
    await userEvent.type(screen.getByLabelText(/Other names/), 'ek ton alpha');
    await userEvent.click(screen.getByRole('button', { name: 'Save product' }));

    await waitFor(() => expect(screen.getByText('Inventory list')).toBeInTheDocument());
    expect(sentBody).toMatchObject({
      category_id: 1,
      brand_id: 1,
      model: 'AC-12INV',
      display_name: 'Alpha AC-12INV Inverter AC 1 Ton',
      unit: 'set',
      retail_price: 120000,
      tax_rate_pct: 18,
      track_serial: true,
      aliases: ['ek ton alpha'],
    });
  });

  it('loads product in edit mode and patches price', async () => {
    let patchBody: Record<string, unknown> | null = null;
    stubFetch((u, init) => {
      if (u.pathname.endsWith('/products/2') && init?.method === 'PATCH') {
        patchBody = JSON.parse(String(init.body)) as Record<string, unknown>;
        return json(productPatch);
      }
      if (u.pathname.endsWith('/products/2')) return json(productGet);
      return json({});
    });
    renderApp(routes, '/inventory/2/edit');
    expect(await screen.findByText('Alpha AC-18INV Inverter AC 1.5 Ton')).toBeInTheDocument();
    expect(screen.getByText('Stock cannot be edited here.')).toBeInTheDocument();

    const priceInput = screen.getByLabelText(/Retail price/);
    await waitFor(() => expect(priceInput).toHaveValue(150000));
    expect(priceInput).toHaveAttribute('min', '0.01');
    expect(priceInput).toHaveAttribute('step', '0.01');
    await userEvent.clear(priceInput);
    await userEvent.type(priceInput, '155000');
    await userEvent.click(screen.getByRole('button', { name: 'Save product' }));

    await waitFor(() => expect(screen.getByText('Inventory list')).toBeInTheDocument());
    expect(patchBody).toMatchObject({ retail_price: 155000 });
  });
});

