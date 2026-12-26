import type { z } from 'zod';
import { ApiError, request, requestBlob } from './http';
import {
  billsList,
  brandsList,
  categoriesList,
  customerDetail,
  customersList,
  importResult,
  khataResponse,
  loginResponse,
  meResponse,
  productDetail,
  productsList,
  reminderLinkResponse,
  reportSummary,
  salesByDay,
  topProducts,
  unpaidReport,
} from './schemas';

function parse<T>(schema: z.ZodType<T>, data: unknown): T {
  const r = schema.safeParse(data);
  if (!r.success) {
    const fields = [...new Set(r.error.issues.map((i) => i.path.join('.') || '(root)'))].slice(0, 5).join(', '); // names only, never values
    throw new ApiError(0, 'contract_mismatch', `The server's reply had missing or wrong fields: ${fields}.`, r.error.issues);
  }
  return r.data;
}

export const login = async (phone: string, password: string) =>
  parse(loginResponse, await request('/auth/login', { method: 'POST', body: { phone, password } }));
export const fetchMe = async () => parse(meResponse, await request('/auth/me'));

export const listCategories = async () => parse(categoriesList, await request('/categories'));
export const listBrands = async () => parse(brandsList, await request('/brands'));
export const listProducts = async (q: { search?: string; category_id?: number; stock_status?: string; page?: number }) =>
  parse(productsList, await request('/products', { query: { ...q, page_size: 20 } }));
export const getProduct = async (id: number) => parse(productDetail, await request(`/products/${id}`));

export type CreateProductInput = {
  category_id: number;
  brand_id?: number | null;
  model: string;
  variant: string;
  display_name: string;
  unit: string;
  specs?: Record<string, string | number | boolean>;
  retail_price: number;
  tax_rate_pct: number;
  low_stock_threshold?: number | null;
  track_serial?: boolean;
  aliases?: string[];
};
export const createProduct = async (body: CreateProductInput) =>
  parse(productDetail, await request('/products', { method: 'POST', body }));

export type PatchProductInput = {
  retail_price?: number;
  price_list_date?: string | null;
  low_stock_threshold?: number | null;
  aliases?: string[];
};
export const patchProduct = async (id: number, body: PatchProductInput) =>
  parse(productDetail, await request(`/products/${id}`, { method: 'PATCH', body }));

export const importProducts = async (file: File, dryRun: boolean) => {
  const form = new FormData();
  form.append('file', file);
  return parse(importResult, await request('/products/import', { method: 'POST', query: { dry_run: dryRun }, body: form }));
};

export const listBills = async (q: { search?: string; status?: string; payment_status?: string; delivered?: boolean; from?: string; to?: string; page?: number }) =>
  parse(billsList, await request('/bills', { query: { ...q, page_size: 20 } }));
// The response is the full bill; the board only needs success, then refetches the list.
export const deliverBill = async (id: number): Promise<void> => { await request<unknown>(`/bills/${id}/deliver`, { method: 'POST' }); };
export const fetchBillPdf = (id: number) => requestBlob(`/bills/${id}/pdf`);

export const listCustomers = async (q: { search?: string; customer_type?: string; has_balance?: boolean; page?: number }) =>
  parse(customersList, await request('/customers', { query: { ...q, page_size: 20 } }));
export const getCustomer = async (id: number) => parse(customerDetail, await request(`/customers/${id}`));

export type CreateCustomerInput = {
  name: string;
  customer_type: 'regular' | 'shop';
  business_name?: string | null;
  phone?: string | null;
  area?: string | null;
  consent?: { status: 'opted_in' | 'opted_out'; method: 'dashboard' };
};
export const createCustomer = async (body: CreateCustomerInput) =>
  parse(customerDetail, await request('/customers', { method: 'POST', body }));

export const importCustomers = async (file: File, dryRun: boolean, consent = false) => {
  const form = new FormData();
  form.append('file', file);
  return parse(
    importResult,
    await request('/customers/import', {
      method: 'POST',
      query: { dry_run: dryRun, consent: consent ? true : undefined },
      body: form,
    }),
  );
};

export const getCustomerKhata = async (id: number, q: { from?: string; to?: string } = {}) =>
  parse(khataResponse, await request(`/customers/${id}/khata`, { query: q }));

export const getCustomerReminderLink = async (id: number) =>
  parse(reminderLinkResponse, await request(`/customers/${id}/reminder-link`));

export type ReportPeriod = 'today' | 'week' | 'month';
export const getReportSummary = async (period: ReportPeriod) => parse(reportSummary, await request('/reports/summary', { query: { period } }));
export const getSalesByDay = async (q: { from?: string; to?: string }) => parse(salesByDay, await request('/reports/sales-by-day', { query: q }));
export const getTopProducts = async (q: { from?: string; to?: string }) => parse(topProducts, await request('/reports/top-products', { query: q }));
export const getUnpaidReport = async () => parse(unpaidReport, await request('/reports/unpaid'));
