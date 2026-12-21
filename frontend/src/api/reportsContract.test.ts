import { describe, expect, it } from 'vitest';
import days from '../mocks/fixtures/report_sales_by_day_response.json';
import summary from '../mocks/fixtures/report_summary_response.json';
import top from '../mocks/fixtures/report_top_products_response.json';
import unpaid from '../mocks/fixtures/report_unpaid_response.json';
import { reportSummary, salesByDay, topProducts, unpaidReport } from './schemas';

describe('report schemas accept the Week 1 samples unchanged', () => {
  it.each([['summary', reportSummary, summary], ['sales-by-day', salesByDay, days], ['top-products', topProducts, top], ['unpaid', unpaidReport, unpaid]] as const)(
    '%s', (_n, schema, data) => expect(schema.safeParse(data).success).toBe(true));
  it('rejects a summary that is missing a documented field', () => {
    const { sales_total: _omit, ...rest } = summary;
    void _omit;
    expect(reportSummary.safeParse(rest).success).toBe(false);
  });
});
