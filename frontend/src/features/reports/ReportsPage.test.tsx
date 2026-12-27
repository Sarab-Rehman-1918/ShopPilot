import { fireEvent, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import { describe, expect, it, vi } from 'vitest';
import days from '../../mocks/fixtures/report_sales_by_day_response.json';
import summary from '../../mocks/fixtures/report_summary_response.json';
import top from '../../mocks/fixtures/report_top_products_response.json';
import unpaid from '../../mocks/fixtures/report_unpaid_response.json';
import { formatRs } from '../../lib/format';
import { json, renderApp, stubFetch } from '../../test/utils';
import { ReportsPage } from './ReportsPage';

type Key = 'summary' | 'days' | 'top' | 'unpaid';
const fx = { summary, days, top, unpaid };
function serve(over: Partial<Record<Key, () => Response>> = {}) {
  stubFetch((u) => {
    const key = (['summary', 'days', 'top', 'unpaid'] as const).find((k) => u.pathname.endsWith({ summary: '/reports/summary', days: '/reports/sales-by-day', top: '/reports/top-products', unpaid: '/reports/unpaid' }[k]));
    return key ? (over[key] ?? (() => json(fx[key])))() : json({ error: { code: 'x', message: 'unexpected call' } }, 500);
  });
}
const calls = () => vi.mocked(fetch).mock.calls.map((c) => new URL(String(c[0]), 'http://t'));
// Labels such as "Sales total" are also table headers, so pick the summary card's <dt>.
const card = (label: string) => within(screen.getAllByText(label).find((e) => e.tagName === 'DT')!.closest('div')!);
const findCard = async (label: string) => within(await screen.findByText(label, { selector: 'dt' }).then((e) => e.closest('div')!));

describe('ReportsPage', () => {
  it('shows summary values exactly as the server supplied them', async () => {
    serve();
    renderApp(<ReportsPage />);
    expect((await findCard('Sales total')).getByText(formatRs(summary.sales_total))).toBeInTheDocument();
    expect(screen.getByText(/^Today:/)).toBeInTheDocument();
    expect(card('Money received').getByText(formatRs(summary.money_received))).toBeInTheDocument();
    expect(card('Bills confirmed').getByText(String(summary.bills_confirmed))).toBeInTheDocument();
    const stockAlerts = card('Stock alerts');
    const lowStock = stockAlerts.getByText('Low stock').closest('.stock-indicator') as HTMLElement;
    const outStock = stockAlerts.getByText('Out of stock').closest('.stock-indicator') as HTMLElement;
    const notCounted = stockAlerts.getByText('Not counted').closest('.stock-indicator') as HTMLElement;
    expect(within(lowStock).getByText(String(summary.stock_alerts.low))).toBeInTheDocument();
    expect(within(outStock).getByText(String(summary.stock_alerts.out))).toBeInTheDocument();
    expect(within(notCounted).getByText(String(summary.stock_alerts.unknown))).toBeInTheDocument();
    expect(calls().find((u) => u.pathname.endsWith('/summary'))!.searchParams.get('period')).toBe('today');
  });
  it('requests the chosen period from the summary endpoint', async () => {
    serve({ summary: () => json({ ...summary, period: 'month' }) });
    renderApp(<ReportsPage />);
    await userEvent.selectOptions(await screen.findByLabelText(/Period/), 'week');
    await vi.waitFor(() => expect(calls().some((u) => u.pathname.endsWith('/summary') && u.searchParams.get('period') === 'week')).toBe(true));
    expect(await screen.findByText(/^This month:/)).toBeInTheDocument();
  });
  it('offers an accessible chart with a table alternative', async () => {
    serve();
    renderApp(<ReportsPage />);
    expect(await screen.findByRole('img', { name: /Bar chart of daily sales/ })).toBeInTheDocument();
    const toggle = screen.getByRole('button', { name: 'Table view' });
    expect(toggle).toHaveAttribute('aria-pressed', 'false');
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-pressed', 'true');
    expect(within(screen.getByRole('table', { name: 'Daily sales' })).getAllByRole('row')).toHaveLength(days.days.length + 1);
  });
  it('sends the date range only to the endpoints that document it, and blocks a reversed range', async () => {
    serve();
    renderApp(<ReportsPage />);
    await screen.findByRole('img', { name: /Bar chart/ });
    fireEvent.change(screen.getByLabelText('From date'), { target: { value: '2026-12-01' } });
    fireEvent.change(screen.getByLabelText('To date'), { target: { value: '2026-12-05' } });
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }));
    await vi.waitFor(() => expect(calls().some((u) => u.pathname.endsWith('/sales-by-day') && u.searchParams.get('from') === '2026-12-01' && u.searchParams.get('to') === '2026-12-05')).toBe(true));
    expect(calls().some((u) => u.pathname.endsWith('/top-products') && u.searchParams.get('from') === '2026-12-01')).toBe(true);
    expect(calls().filter((u) => u.pathname.endsWith('/summary')).every((u) => !u.searchParams.has('from'))).toBe(true);
    const before = calls().length;
    fireEvent.change(screen.getByLabelText('From date'), { target: { value: '2026-12-09' } });
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('From date must be on or before');
    expect(calls()).toHaveLength(before);
    await userEvent.click(screen.getByRole('button', { name: 'Reset' }));
    expect(screen.getByLabelText('From date')).toHaveValue('');
    expect(screen.getByLabelText('To date')).toHaveValue('');
    expect(screen.queryByRole('button', { name: 'Reset' })).toBeNull();
  });
  it('lists top products and links unpaid customers to their khata', async () => {
    serve();
    renderApp(<ReportsPage />);
    const t = within(await screen.findByRole('table', { name: 'Top products' }));
    expect(t.getByText(top.items[0].display_name)).toBeInTheDocument();
    expect(t.getByText(formatRs(top.items[0].sales_total))).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'Usman Raza (DEMO)' })).toHaveAttribute('href', '/customers/2');
    expect(screen.getByText(/Bill #2, since 7 Dec 2026/)).toBeInTheDocument();
  });
  it('shows an empty state per section', async () => {
    serve({ days: () => json({ ...days, days: [] }), top: () => json({ ...top, items: [] }), unpaid: () => json({ total: 0, items: [] }) });
    renderApp(<ReportsPage />);
    expect(await screen.findByText('No daily sales to show.')).toBeInTheDocument();
    expect(screen.getByText('No products sold in this range.')).toBeInTheDocument();
    expect(screen.getByText('No customers owe money.')).toBeInTheDocument();
  });
  it('keeps other sections working when one fails, and retries', async () => {
    let n = 0;
    serve({ summary: () => (++n === 1 ? json({ error: { code: 'x', message: 'Summary problem.' } }, 500) : json(summary)) });
    renderApp(<ReportsPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Summary problem.');
    expect(await screen.findByRole('table', { name: 'Top products' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await card('Sales total').findByText(formatRs(summary.sales_total))).toBeInTheDocument();
  });
  it('passes axe', async () => {
    serve();
    const { container } = renderApp(<ReportsPage />);
    await screen.findByRole('table', { name: 'Top products' });
    await screen.findByRole('link', { name: 'Usman Raza (DEMO)' });
    expect(await axe(container)).toHaveNoViolations();
  });
});
