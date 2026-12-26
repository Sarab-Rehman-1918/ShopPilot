// MOCK LAYER (MSW). Every response body is based on unmodified sample files. Anything not from a sample is marked MOCK-ONLY.
import { http, HttpResponse } from 'msw';
import loginReq from './fixtures/auth_login_request.json';
import loginRes from './fixtures/auth_login_response.json';
import me from './fixtures/auth_me_response.json';
import productsFixture from './fixtures/products_list_response.json';
import productGetFixture from './fixtures/product_get_response.json';
import productCreateFixture from './fixtures/product_create_response.json';
import productsImportFixture from './fixtures/products_import_response.json';
import categories from './fixtures/categories_list_response.json';
import brands from './fixtures/brands_list_response.json';
import bills from './fixtures/bills_list_response.json';
import delivered from './fixtures/bill_deliver_response.json';
import customersFixture from './fixtures/customers_list_response.json';
import customerGetFixture from './fixtures/customer_get_response.json';
import customerKhataFixture from './fixtures/customer_khata_response.json';
import customerReminderFixture from './fixtures/customer_reminder_link_response.json';
import customersImportFixture from './fixtures/customers_import_response.json';
import reportSummaryFixture from './fixtures/report_summary_response.json';
import reportDaysFixture from './fixtures/report_sales_by_day_response.json';
import reportTopFixture from './fixtures/report_top_products_response.json';
import reportUnpaidFixture from './fixtures/report_unpaid_response.json';
import type { CustomerDetail, KhataEntry, Product, ProductDetail } from '../api/schemas';

const API = '*/api/v1';
const unauth = { error: { code: 'not_logged_in', message: 'Not logged in or token expired' } }; // documented E401 sample
const notFound = { error: { code: 'not_found', message: 'Not found in your shop' } }; // documented E404 sample
const deny = () => HttpResponse.json(unauth, { status: 401 });
const authed = (r: Request) => Boolean(r.headers.get('Authorization'));

function toProductDetail(p: Product): ProductDetail {
  if (p.id === productGetFixture.id) return structuredClone(productGetFixture) as ProductDetail;
  const cat = categories.items.find((c) => c.name === p.category) ?? { id: 1, name: p.category };
  const brand = p.brand ? brands.items.find((b) => b.name === p.brand) ?? { id: 1, name: p.brand } : null;
  return {
    id: p.id,
    category: { id: cat.id, name: cat.name },
    brand: brand ? { id: brand.id, name: brand.name } : null,
    model: p.model,
    variant: p.variant,
    display_name: p.display_name,
    item_type: p.stock_status === 'not_tracked' ? 'service' : 'goods',
    unit: p.unit,
    colour: null,
    specs: {},
    retail_price: p.retail_price,
    price_includes_tax: true,
    tax_rate_pct: 18,
    wholesale_price: null,
    price_list_date: null,
    stock_qty: p.stock_qty,
    stock_status: p.stock_status,
    low_stock_threshold: p.low_stock_threshold,
    track_serial: false,
    warranty_text: null,
    aliases: [],
    is_active: true,
  };
}

// Fresh state per call, so tests and the browser worker never share mutations.
export function createHandlers() {
  // MOCK-ONLY: every confirmed sample bill is already delivered, so bill 2 starts undelivered to exercise the action.
  const undelivered = new Set([2]);
  const productDetails = new Map<number, ProductDetail>(
    (productsFixture.items as Product[]).map((p) => [p.id, toProductDetail(p)]),
  );
  let nextProductId = Math.max(...productsFixture.items.map((p) => p.id)) + 1;

  const customerDetails = new Map<number, CustomerDetail>(
    customersFixture.items.map((c) => {
      if (c.id === customerGetFixture.id) return [c.id, structuredClone(customerGetFixture) as CustomerDetail];
      return [
        c.id,
        {
          ...c,
          customer_type: c.customer_type as 'regular' | 'shop',
          default_discount_pct: c.customer_type === 'shop' ? 6 : 4,
          consent: c.phone ? { status: 'opted_in', method: 'contact_card', recorded_at: '2026-12-01T10:00:00+05:00' } : null,
        },
      ];
    }),
  );
  let nextCustomerId = Math.max(...customersFixture.items.map((c) => c.id)) + 1;

  return [
    http.post(`${API}/auth/login`, async ({ request }) => {
      const b = (await request.json().catch(() => ({}))) as { phone?: string; password?: string };
      return b.phone === loginReq.phone && b.password === loginReq.password ? HttpResponse.json(loginRes) : deny();
    }),
    http.get(`${API}/auth/me`, ({ request }) => (authed(request) ? HttpResponse.json(me) : deny())),
    http.get(`${API}/categories`, ({ request }) => (authed(request) ? HttpResponse.json(categories) : deny())),
    http.get(`${API}/brands`, ({ request }) => (authed(request) ? HttpResponse.json(brands) : deny())),

    http.get(`${API}/products`, ({ request }) => {
      if (!authed(request)) return deny();
      // MOCK-ONLY filtering: text match, category name, exact stock_status. Paging is not simulated.
      const q = new URL(request.url).searchParams;
      const s = q.get('search')?.toLowerCase();
      const cat = categories.items.find((c) => String(c.id) === q.get('category_id'))?.name;
      const st = q.get('stock_status');
      const all: Product[] = [...productDetails.values()].map((d) => ({
        id: d.id,
        display_name: d.display_name,
        model: d.model,
        variant: d.variant,
        retail_price: d.retail_price,
        stock_qty: d.stock_qty,
        stock_status: d.stock_status,
        low_stock_threshold: d.low_stock_threshold,
        unit: d.unit,
        category: d.category.name,
        brand: d.brand?.name ?? null,
      }));
      const items = all.filter((p) =>
        (!s || `${p.display_name} ${p.model} ${p.brand ?? ''}`.toLowerCase().includes(s)) && (!cat || p.category === cat) && (!st || p.stock_status === st));
      return HttpResponse.json({ ...productsFixture, items, total: items.length, page: 1 });
    }),
    http.get(`${API}/products/:id`, ({ request, params }) => {
      if (!authed(request)) return deny();
      const found = productDetails.get(Number(params.id));
      return found ? HttpResponse.json(found) : HttpResponse.json(notFound, { status: 404 });
    }),
    http.post(`${API}/products`, async ({ request }) => {
      if (!authed(request)) return deny();
      const b = (await request.json().catch(() => ({}))) as Partial<{
        category_id: number; brand_id: number | null; model: string; variant: string;
        display_name: string; unit: string; specs: Record<string, string | number | boolean>;
        retail_price: number; tax_rate_pct: number; low_stock_threshold: number | null;
        track_serial: boolean; aliases: string[];
      }>;
      if (!b.category_id || !b.model?.trim() || !b.display_name?.trim() || !b.unit || !b.retail_price || b.retail_price <= 0) {
        return HttpResponse.json({ error: { code: 'invalid_data', message: 'Invalid data (field-level errors)' } }, { status: 422 });
      }
      const cat = categories.items.find((c) => c.id === b.category_id);
      if (!cat) return HttpResponse.json({ error: { code: 'invalid_data', message: 'Category not found.' } }, { status: 422 });
      const brand = b.brand_id ? brands.items.find((br) => br.id === b.brand_id) ?? null : null;
      const duplicate = [...productDetails.values()].some(
        (p) => (p.brand?.id ?? null) === (brand?.id ?? null) && p.model.toLowerCase() === b.model!.trim().toLowerCase() && p.variant.toLowerCase() === (b.variant ?? '').trim().toLowerCase(),
      );
      if (duplicate) {
        return HttpResponse.json({ error: { code: 'conflict', message: 'A product with this brand, model and variant already exists.' } }, { status: 409 });
      }
      const id = nextProductId++;
      // MOCK-ONLY: uses product_create_response shape with unknown stock_status.
      const created: ProductDetail = {
        ...(productCreateFixture as ProductDetail),
        id,
        category: { id: cat.id, name: cat.name },
        brand: brand ? { id: brand.id, name: brand.name } : null,
        model: b.model.trim(),
        variant: (b.variant ?? '').trim(),
        display_name: b.display_name.trim(),
        unit: b.unit,
        specs: b.specs ?? {},
        retail_price: b.retail_price,
        tax_rate_pct: b.tax_rate_pct ?? 18,
        stock_qty: null,
        stock_status: cat.name === 'Service' ? 'not_tracked' : 'unknown',
        low_stock_threshold: b.low_stock_threshold ?? null,
        track_serial: b.track_serial ?? cat.track_serial_default,
        warranty_text: null,
        aliases: b.aliases ?? [],
        is_active: true,
      };
      productDetails.set(id, created);
      return HttpResponse.json(created, { status: 201 });
    }),
    http.patch(`${API}/products/:id`, async ({ request, params }) => {
      if (!authed(request)) return deny();
      const id = Number(params.id);
      const existing = productDetails.get(id);
      if (!existing) return HttpResponse.json(notFound, { status: 404 });
      const b = (await request.json().catch(() => ({}))) as Partial<{
        retail_price: number; price_list_date: string | null; low_stock_threshold: number | null; aliases: string[];
      }>;
      if (b.retail_price !== undefined && b.retail_price <= 0) {
        return HttpResponse.json({ error: { code: 'invalid_data', message: 'Price must be more than 0' } }, { status: 422 });
      }
      const updated: ProductDetail = {
        ...existing,
        retail_price: b.retail_price ?? existing.retail_price,
        price_list_date: b.price_list_date !== undefined ? b.price_list_date : existing.price_list_date,
        low_stock_threshold: b.low_stock_threshold !== undefined ? b.low_stock_threshold : existing.low_stock_threshold,
        aliases: b.aliases ?? existing.aliases,
      };
      productDetails.set(id, updated);
      return HttpResponse.json(updated);
    }),
    http.post(`${API}/products/import`, ({ request }) => {
      if (!authed(request)) return deny();
      const dryRun = new URL(request.url).searchParams.get('dry_run') !== 'false';
      // MOCK-ONLY: returns the documented sample errors with dry_run matching the query parameter.
      return HttpResponse.json({ ...productsImportFixture, dry_run: dryRun });
    }),

    http.get(`${API}/bills`, ({ request }) => {
      if (!authed(request)) return deny();
      const q = new URL(request.url).searchParams;
      const s = q.get('search')?.toLowerCase();
      const d = q.get('delivered');
      const items = bills.items
        .map((b) => ({ ...b, is_delivered: b.is_delivered && !undelivered.has(b.id) }))
        .filter((b) => (!q.get('status') || b.status === q.get('status')) && (!q.get('payment_status') || b.payment_status === q.get('payment_status'))
          && (d === null || String(b.is_delivered) === d) && (!s || `${b.bill_no ?? ''} ${b.customer?.name ?? ''}`.toLowerCase().includes(s)));
      return HttpResponse.json({ ...bills, items, total: items.length, page: 1 });
    }),
    http.post(`${API}/bills/:id/deliver`, ({ request, params }) => {
      if (!authed(request)) return deny();
      const id = Number(params.id);
      // MOCK-ONLY: the 409 body uses the documented error shape; its code and message are invented (no sample exists).
      if (!undelivered.has(id)) return HttpResponse.json({ error: { code: 'conflict', message: 'This bill cannot be marked delivered.' } }, { status: 409 });
      undelivered.delete(id);
      return HttpResponse.json(delivered);
    }),
    http.get(`${API}/bills/:id/pdf`, ({ request }) => {
      if (!authed(request)) return deny();
      // MOCK-ONLY placeholder bytes: the real PDF has no sample.
      return new HttpResponse('%PDF-1.1\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj 3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 100]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF', { headers: { 'Content-Type': 'application/pdf' } });
    }),

    http.get(`${API}/customers`, ({ request }) => {
      if (!authed(request)) return deny();
      // MOCK-ONLY filtering: search, customer_type, has_balance. Paging is not simulated.
      const q = new URL(request.url).searchParams;
      const s = q.get('search')?.toLowerCase();
      const t = q.get('customer_type');
      const hb = q.get('has_balance');
      const items = [...customerDetails.values()].filter((c) =>
        (!s || `${c.name} ${c.business_name ?? ''} ${c.area ?? ''} ${c.phone ?? ''}`.toLowerCase().includes(s))
        && (!t || c.customer_type === t)
        && (hb !== 'true' || c.balance > 0)
        && (hb !== 'false' || c.balance <= 0));
      return HttpResponse.json({ ...customersFixture, items, total: items.length, page: 1 });
    }),
    http.post(`${API}/customers`, async ({ request }) => {
      if (!authed(request)) return deny();
      const b = (await request.json().catch(() => ({}))) as Partial<{
        name: string; customer_type: 'regular' | 'shop'; business_name: string | null;
        phone: string | null; area: string | null; consent: { status: string; method: string };
      }>;
      if (!b.name?.trim() || (b.customer_type !== 'regular' && b.customer_type !== 'shop')) {
        return HttpResponse.json({ error: { code: 'invalid_data', message: 'Invalid data (field-level errors)' } }, { status: 422 });
      }
      const phone = b.phone?.trim() || null;
      if (phone && [...customerDetails.values()].some((c) => c.phone === phone)) {
        return HttpResponse.json({ error: { code: 'conflict', message: 'This phone number is already a customer' } }, { status: 409 });
      }
      const id = nextCustomerId++;
      const created: CustomerDetail = {
        id,
        name: b.name.trim(),
        customer_type: b.customer_type,
        business_name: b.business_name?.trim() || null,
        phone,
        area: b.area?.trim() || null,
        discount_pct: null,
        credit_limit: null,
        notes: null,
        is_active: true,
        balance: 0,
        default_discount_pct: b.customer_type === 'shop' ? 6 : 4,
        consent: b.consent ? { status: b.consent.status, method: b.consent.method, recorded_at: new Date().toISOString() } : null,
      };
      customerDetails.set(id, created);
      return HttpResponse.json(created, { status: 201 });
    }),
    http.post(`${API}/customers/import`, ({ request }) => {
      if (!authed(request)) return deny();
      const dryRun = new URL(request.url).searchParams.get('dry_run') !== 'false';
      return HttpResponse.json({ ...customersImportFixture, dry_run: dryRun });
    }),
    http.get(`${API}/customers/:id`, ({ request, params }) => {
      if (!authed(request)) return deny();
      const found = customerDetails.get(Number(params.id));
      return found ? HttpResponse.json(found) : HttpResponse.json(notFound, { status: 404 });
    }),
    http.get(`${API}/customers/:id/khata`, ({ request, params }) => {
      if (!authed(request)) return deny();
      const id = Number(params.id);
      const cust = customerDetails.get(id);
      if (!cust) return HttpResponse.json(notFound, { status: 404 });
      const q = new URL(request.url).searchParams;
      const from = q.get('from');
      const to = q.get('to');
      let entries: KhataEntry[] = [];
      if (id === 1) {
        entries = customerKhataFixture.entries;
      } else if (id === 2) {
        // MOCK-ONLY: customer 2's unpaid Bill 2 from bills_list_response.json so non-zero khata can be inspected.
        entries = [{
          id: 4, entry_at: '2026-12-07T14:15:00+05:00', entry_type: 'sale', description: 'Bill 2',
          bill_id: 2, bill_no: 2, payment_id: null, debit: 22560, credit: 0, running_balance: 22560,
        }];
      }
      const filtered = entries.filter((e) => {
        const d = e.entry_at.slice(0, 10);
        return (!from || d >= from) && (!to || d <= to);
      });
      return HttpResponse.json({
        customer: { id: cust.id, name: cust.name, phone: cust.phone },
        balance: cust.balance,
        entries: filtered,
      });
    }),
    http.get(`${API}/customers/:id/reminder-link`, ({ request, params }) => {
      if (!authed(request)) return deny();
      const id = Number(params.id);
      const cust = customerDetails.get(id);
      if (!cust) return HttpResponse.json(notFound, { status: 404 });
      // MOCK-ONLY 409 check: no phone or zero balance cannot build a WhatsApp reminder link.
      if (!cust.phone) return HttpResponse.json({ error: { code: 'conflict', message: 'Customer has no phone number.' } }, { status: 409 });
      if (cust.balance <= 0) return HttpResponse.json({ error: { code: 'conflict', message: 'Customer has no unpaid balance.' } }, { status: 409 });
      if (id === customerReminderFixture.customer_id) return HttpResponse.json(customerReminderFixture);
      const text = `Assalam o Alaikum ${cust.name}, ${me.shop.name} ka aap ki taraf Rs ${cust.balance.toLocaleString('en-PK')} baqi hai. Shukriya.`;
      return HttpResponse.json({
        customer_id: cust.id,
        balance: cust.balance,
        phone: cust.phone,
        text,
        wa_me_link: `https://wa.me/${cust.phone.replace(/^\+/, '')}?text=${encodeURIComponent(text)}`,
      });
    }),

    // MOCK-ONLY: the report samples are single snapshots. Every request returns the sample unchanged, whatever
    // period/from/to/limit is sent, so the UI shows the server-supplied period and dates exactly as the sample states them.
    http.get(`${API}/reports/summary`, ({ request }) => (authed(request) ? HttpResponse.json(reportSummaryFixture) : deny())),
    http.get(`${API}/reports/sales-by-day`, ({ request }) => (authed(request) ? HttpResponse.json(reportDaysFixture) : deny())),
    http.get(`${API}/reports/top-products`, ({ request }) => (authed(request) ? HttpResponse.json(reportTopFixture) : deny())),
    http.get(`${API}/reports/unpaid`, ({ request }) => (authed(request) ? HttpResponse.json(reportUnpaidFixture) : deny())),
    // MOCK-ONLY catch-all so an unmocked endpoint fails loudly instead of reaching a real server.
    http.all(`${API}/*`, ({ request }) =>
      HttpResponse.json({ error: { code: 'mock_not_implemented', message: `No mock for ${request.method} ${new URL(request.url).pathname}` } }, { status: 501 })),
  ];
}
