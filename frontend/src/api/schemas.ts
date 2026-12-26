// Hand-written from Ali's samples + docx (the YAML has no field schemas). Checked in contract.test.ts.
import { z } from 'zod';

export const PRODUCT_UNITS = ['piece', 'set', 'pair', 'box', 'dozen', 'metre', 'job'] as const;
export const productUnit = z.enum(PRODUCT_UNITS);
export type ProductUnit = z.infer<typeof productUnit>;

export const stockStatus = z.enum(['ok', 'low', 'out', 'unknown', 'not_tracked']);
const user = z.object({ id: z.number(), name: z.string(), phone: z.string(), role: z.string() });
export const loginResponse = z.object({
  access_token: z.string(), token_type: z.string(), expires_in: z.number(), user,
  shop: z.object({ id: z.number(), name: z.string() }),
});
export const meResponse = z.object({ user, shop: z.object({ id: z.number(), name: z.string(), city: z.string().nullable() }) });

export const productItem = z.object({
  id: z.number(), display_name: z.string(), model: z.string(), variant: z.string(),
  retail_price: z.number(), stock_qty: z.number().nullable(), stock_status: stockStatus,
  low_stock_threshold: z.number().nullable(), unit: z.string(), category: z.string(), brand: z.string().nullable(),
});
export const productsList = z.object({
  items: z.array(productItem), page: z.number(), page_size: z.number(), total: z.number(),
});
export const categoryItem = z.object({
  id: z.number(), name: z.string(), default_unit: z.string(),
  track_serial_default: z.boolean(), spec_keys: z.array(z.string()),
});
export const categoriesList = z.object({ items: z.array(categoryItem) });
export const brandItem = z.object({ id: z.number(), name: z.string() });
export const brandsList = z.object({ items: z.array(brandItem) });
export const productDetail = z.object({
  id: z.number(),
  category: z.object({ id: z.number(), name: z.string() }),
  brand: z.object({ id: z.number(), name: z.string() }).nullable(),
  model: z.string(), variant: z.string(), display_name: z.string(),
  item_type: z.string(), unit: z.string(), colour: z.string().nullable(),
  specs: z.record(z.union([z.string(), z.number(), z.boolean(), z.null()])),
  retail_price: z.number(), price_includes_tax: z.boolean(), tax_rate_pct: z.number(),
  wholesale_price: z.number().nullable(), price_list_date: z.string().nullable(),
  stock_qty: z.number().nullable(), stock_status: stockStatus,
  low_stock_threshold: z.number().nullable(), track_serial: z.boolean(),
  warranty_text: z.string().nullable(), aliases: z.array(z.string()), is_active: z.boolean(),
});
export const importErrorItem = z.object({ row: z.number(), column: z.string().nullable(), message: z.string() });
export const importResult = z.object({
  dry_run: z.boolean(), rows_total: z.number(), rows_ok: z.number(), rows_with_errors: z.number(),
  errors: z.array(importErrorItem),
});

export type Product = z.infer<typeof productItem>;
export type ProductDetail = z.infer<typeof productDetail>;
export type Category = z.infer<typeof categoryItem>;
export type Brand = z.infer<typeof brandItem>;
export type StockStatus = z.infer<typeof stockStatus>;
export type ImportResult = z.infer<typeof importResult>;

export const billItem = z.object({
  id: z.number(), bill_no: z.number().nullable(),
  status: z.enum(['draft', 'sent', 'confirmed', 'cancelled', 'expired']),
  payment_status: z.enum(['unpaid', 'partial', 'paid']).nullable(),
  is_delivered: z.boolean(), total: z.number(), paid: z.number(), due: z.number(),
  created_at: z.string(), confirmed_at: z.string().nullable(),
  customer: z.object({ id: z.number(), name: z.string(), phone: z.string().nullable() }).nullable(),
  items_count: z.number(), needs_review: z.boolean(),
});
export const billsList = z.object({ items: z.array(billItem), page: z.number(), page_size: z.number(), total: z.number() });
export type Bill = z.infer<typeof billItem>;

export const customerType = z.enum(['regular', 'shop']);
export const customerItem = z.object({
  id: z.number(), name: z.string(), customer_type: customerType,
  business_name: z.string().nullable(), phone: z.string().nullable(), area: z.string().nullable(),
  discount_pct: z.number().nullable(), credit_limit: z.number().nullable(), notes: z.string().nullable(),
  is_active: z.boolean(), balance: z.number(),
});
export const customersList = z.object({
  items: z.array(customerItem), page: z.number(), page_size: z.number(), total: z.number(),
});
export const customerConsent = z.object({
  status: z.string(), method: z.string(), recorded_at: z.string(),
});
export const customerDetail = customerItem.extend({
  default_discount_pct: z.number().nullable().optional(),
  consent: customerConsent.nullable().optional(),
});
export const khataEntry = z.object({
  id: z.number(), entry_at: z.string(), entry_type: z.string(), description: z.string(),
  bill_id: z.number().nullable(), bill_no: z.number().nullable(), payment_id: z.number().nullable(),
  debit: z.number(), credit: z.number(), running_balance: z.number(),
});
export const khataResponse = z.object({
  customer: z.object({ id: z.number(), name: z.string(), phone: z.string().nullable() }),
  balance: z.number(),
  entries: z.array(khataEntry),
});
export const reminderLinkResponse = z.object({
  customer_id: z.number(), balance: z.number(), phone: z.string(), text: z.string(), wa_me_link: z.string(),
});

export type Customer = z.infer<typeof customerItem>;
export type CustomerDetail = z.infer<typeof customerDetail>;
export type KhataEntry = z.infer<typeof khataEntry>;
export type KhataResponse = z.infer<typeof khataResponse>;
export type ReminderLinkResponse = z.infer<typeof reminderLinkResponse>;

// Reports (Week 4). Field names come from the report_*_response.json samples.
export const reportSummary = z.object({
  period: z.string(), from: z.string(), to: z.string(), bills_confirmed: z.number(), sales_total: z.number(),
  discount_total: z.number(), money_received: z.number(), unpaid_total_all_customers: z.number(),
  pending_payment_checks: z.number(), stock_alerts: z.object({ low: z.number(), out: z.number(), unknown: z.number() }),
});
export const salesByDay = z.object({
  from: z.string(), to: z.string(), days: z.array(z.object({ date: z.string(), bills: z.number(), sales_total: z.number() })),
});
export const topProducts = z.object({
  from: z.string(), to: z.string(),
  items: z.array(z.object({ product_id: z.number(), display_name: z.string(), quantity: z.number(), sales_total: z.number() })),
});
export const unpaidReport = z.object({
  total: z.number(),
  items: z.array(z.object({
    customer: z.object({ id: z.number(), name: z.string(), phone: z.string().nullable() }), customer_type: z.string(), balance: z.number(),
    oldest_unpaid_bill_no: z.number().nullable(), oldest_unpaid_since: z.string().nullable(),
  })),
});
export type ReportSummary = z.infer<typeof reportSummary>;
export type SalesByDay = z.infer<typeof salesByDay>;
export type TopProducts = z.infer<typeof topProducts>;
export type UnpaidReport = z.infer<typeof unpaidReport>;
