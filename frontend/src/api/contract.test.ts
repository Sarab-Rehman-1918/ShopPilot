import { describe, expect, it } from 'vitest';
import brands from '../mocks/fixtures/brands_list_response.json';
import categories from '../mocks/fixtures/categories_list_response.json';
import login from '../mocks/fixtures/auth_login_response.json';
import me from '../mocks/fixtures/auth_me_response.json';
import products from '../mocks/fixtures/products_list_response.json';
import productCreate from '../mocks/fixtures/product_create_response.json';
import productGet from '../mocks/fixtures/product_get_response.json';
import productPatch from '../mocks/fixtures/product_patch_response.json';
import productsImport from '../mocks/fixtures/products_import_response.json';
import bills from '../mocks/fixtures/bills_list_response.json';
import customers from '../mocks/fixtures/customers_list_response.json';
import customerCreate from '../mocks/fixtures/customer_create_response.json';
import customerGet from '../mocks/fixtures/customer_get_response.json';
import customerKhata from '../mocks/fixtures/customer_khata_response.json';
import customerReminder from '../mocks/fixtures/customer_reminder_link_response.json';
import customersImport from '../mocks/fixtures/customers_import_response.json';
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
} from './schemas';

describe('schemas accept Ali samples unchanged', () => {
  it.each([
    ['login', loginResponse, login],
    ['me', meResponse, me],
    ['products', productsList, products],
    ['categories', categoriesList, categories],
    ['brands', brandsList, brands],
    ['productCreate', productDetail, productCreate],
    ['productGet', productDetail, productGet],
    ['productPatch', productDetail, productPatch],
    ['productsImport', importResult, productsImport],
    ['bills', billsList, bills],
    ['customers', customersList, customers],
    ['customerCreate', customerDetail, customerCreate],
    ['customerGet', customerDetail, customerGet],
    ['customerKhata', khataResponse, customerKhata],
    ['customerReminder', reminderLinkResponse, customerReminder],
    ['customersImport', importResult, customersImport],
  ] as const)(
    '%s', (_n, schema, data) => expect(schema.safeParse(data).success).toBe(true));
  it('keeps unknown stock distinct from out', () => {
    const s = new Set(products.items.map((p) => p.stock_status));
    expect(s.has('unknown') && s.has('out') && s.has('not_tracked')).toBe(true);
  });
});
