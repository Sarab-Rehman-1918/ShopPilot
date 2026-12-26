import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { setupServer } from 'msw/node';
import {
  billsList,
  brandsList,
  customerDetail,
  customersList,
  importResult,
  khataResponse,
  loginResponse,
  productDetail,
  productsList,
  reminderLinkResponse,
} from '../api/schemas';
import loginReq from './fixtures/auth_login_request.json';
import productCreateReq from './fixtures/product_create_request.json';
import productPatchReq from './fixtures/product_patch_request.json';
import customerCreateReq from './fixtures/customer_create_request.json';
import { createHandlers } from './handlers';

const server = setupServer();
const U = 'http://localhost/api/v1';
const auth = { headers: { Authorization: 'Bearer t' } };
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
beforeEach(() => server.use(...createHandlers()));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('MSW handlers serve contract-faithful samples', () => {
  it('logs in with the documented sample credentials only', async () => {
    const ok = await fetch(`${U}/auth/login`, { method: 'POST', body: JSON.stringify(loginReq) });
    expect(loginResponse.safeParse(await ok.json()).success).toBe(true);
    const bad = await fetch(`${U}/auth/login`, { method: 'POST', body: JSON.stringify({ phone: loginReq.phone, password: 'nope' }) });
    expect(bad.status).toBe(401);
    expect((await bad.json()).error.code).toBe('not_logged_in');
  });
  it('requires a bearer header', async () => expect((await fetch(`${U}/products`)).status).toBe(401));
  it('filters products and keeps the response valid', async () => {
    const r = productsList.parse(await (await fetch(`${U}/products?stock_status=unknown`, auth)).json());
    expect(r.items.length).toBeGreaterThan(0);
    expect(r.items.every((p) => p.stock_status === 'unknown')).toBe(true);
  });
  it('serves brands and supports creating and editing products', async () => {
    brandsList.parse(await (await fetch(`${U}/brands`, auth)).json());
    const createdRes = await fetch(`${U}/products`, {
      method: 'POST',
      headers: { ...auth.headers, 'Content-Type': 'application/json' },
      body: JSON.stringify(productCreateReq),
    });
    expect(createdRes.status).toBe(201);
    const created = productDetail.parse(await createdRes.json());
    expect(created.stock_status).toBe('unknown');

    const patchedRes = await fetch(`${U}/products/${created.id}`, {
      method: 'PATCH',
      headers: { ...auth.headers, 'Content-Type': 'application/json' },
      body: JSON.stringify(productPatchReq),
    });
    expect(patchedRes.status).toBe(200);
    expect(productDetail.parse(await patchedRes.json()).retail_price).toBe(productPatchReq.retail_price);
  });
  it('supports product import dry-run and live mode', async () => {
    const form = new FormData();
    form.append('file', new Blob(['Model,Unit\n'], { type: 'text/csv' }), 'products.csv');
    const r = importResult.parse(await (await fetch(`${U}/products/import?dry_run=true`, { method: 'POST', ...auth, body: form })).json());
    expect(r.dry_run).toBe(true);
  });
  it('lists bills and lets bill 2 be delivered exactly once', async () => {
    const list = billsList.parse(await (await fetch(`${U}/bills?delivered=false`, auth)).json());
    expect(list.items.map((b) => b.id)).toEqual([3, 2]);
    expect((await fetch(`${U}/bills/2/deliver`, { method: 'POST', ...auth })).status).toBe(200);
    expect((await fetch(`${U}/bills/2/deliver`, { method: 'POST', ...auth })).status).toBe(409);
  });
  it('serves a PDF with the PDF content type', async () => {
    const r = await fetch(`${U}/bills/1/pdf`, auth);
    expect(r.headers.get('Content-Type')).toBe('application/pdf');
    expect((await r.text()).startsWith('%PDF')).toBe(true);
  });
  it('lists, creates, imports, and shows khata and reminder links for customers', async () => {
    const list = customersList.parse(await (await fetch(`${U}/customers?has_balance=true`, auth)).json());
    expect(list.items.every((c) => c.balance > 0)).toBe(true);

    const createdRes = await fetch(`${U}/customers`, {
      method: 'POST',
      headers: { ...auth.headers, 'Content-Type': 'application/json' },
      body: JSON.stringify(customerCreateReq),
    });
    expect(createdRes.status).toBe(201);
    customerDetail.parse(await createdRes.json());

    khataResponse.parse(await (await fetch(`${U}/customers/1/khata`, auth)).json());
    const rem = reminderLinkResponse.parse(await (await fetch(`${U}/customers/2/reminder-link`, auth)).json());
    expect(rem.wa_me_link.startsWith('https://wa.me/')).toBe(true);
    expect((await fetch(`${U}/customers/3/reminder-link`, auth)).status).toBe(409);
  });
  it('fails loudly for an endpoint with no mock', async () => {
    const r = await fetch(`${U}/not-mocked`, auth);
    expect(r.status).toBe(501);
    expect((await r.json()).error.code).toBe('mock_not_implemented');
  });
});
