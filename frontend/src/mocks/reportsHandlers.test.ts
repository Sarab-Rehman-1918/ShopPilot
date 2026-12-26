import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { setupServer } from 'msw/node';
import { reportSummary, salesByDay, topProducts, unpaidReport } from '../api/schemas';
import summary from './fixtures/report_summary_response.json';
import { createHandlers } from './handlers';

const server = setupServer();
const U = 'http://localhost/api/v1/reports';
const auth = { headers: { Authorization: 'Bearer t' } };
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
beforeEach(() => server.use(...createHandlers()));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('MSW report handlers', () => {
  it.each(['summary', 'sales-by-day', 'top-products', 'unpaid'])('%s needs a bearer header', async (p) => expect((await fetch(`${U}/${p}`)).status).toBe(401));
  it('serve the samples and the bodies pass the schemas', async () => {
    expect(reportSummary.safeParse(await (await fetch(`${U}/summary`, auth)).json()).success).toBe(true);
    expect(salesByDay.safeParse(await (await fetch(`${U}/sales-by-day`, auth)).json()).success).toBe(true);
    expect(topProducts.safeParse(await (await fetch(`${U}/top-products`, auth)).json()).success).toBe(true);
    expect(unpaidReport.safeParse(await (await fetch(`${U}/unpaid`, auth)).json()).success).toBe(true);
  });
  it('are single snapshots: the period parameter does not change the sample (documented mock-only behaviour)', async () => {
    expect(await (await fetch(`${U}/summary?period=month`, auth)).json()).toEqual(summary);
  });
});
