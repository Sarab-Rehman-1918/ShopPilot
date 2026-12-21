import { useState, type FormEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import type { TopProducts, UnpaidReport } from '../../api/schemas';
import { getReportSummary, getSalesByDay, getTopProducts, getUnpaidReport, type ReportPeriod } from '../../api/services';
import { DataTable } from '../../components/DataTable';
import { EmptyState, ErrorState, LoadingState } from '../../components/States';
import { describeError } from '../../lib/errors';
import { formatDay, formatRs } from '../../lib/format';
import { SalesChart } from './SalesChart';

const PERIODS: readonly (readonly [ReportPeriod, string])[] = [['today', 'Today'], ['week', 'This week'], ['month', 'This month']];
const PERIOD_LABEL: Record<string, string> = Object.fromEntries(PERIODS);

function QueryView<T>({ q, label, render }: { q: UseQueryResult<T, Error>; label: string; render: (d: T) => ReactNode }) {
  if (q.isPending) return <LoadingState label={`Loading ${label}`} />;
  if (q.isError) return <ErrorState message={describeError(q.error)} onRetry={() => void q.refetch()} />;
  return <>{render(q.data)}</>;
}
const range = (from: string, to: string) => (from === to ? formatDay(from) : `${formatDay(from)} to ${formatDay(to)}`);

export function ReportsPage() {
  const [period, setPeriod] = useState<ReportPeriod>('today');
  const [draft, setDraft] = useState({ from: '', to: '' });
  const [applied, setApplied] = useState(draft);
  const [rangeError, setRangeError] = useState('');
  const q = { from: applied.from || undefined, to: applied.to || undefined };
  const summary = useQuery({ queryKey: ['reports', 'summary', period], queryFn: () => getReportSummary(period) });
  const days = useQuery({ queryKey: ['reports', 'days', applied], queryFn: () => getSalesByDay(q) });
  const top = useQuery({ queryKey: ['reports', 'top', applied], queryFn: () => getTopProducts(q) });
  const unpaid = useQuery({ queryKey: ['reports', 'unpaid'], queryFn: getUnpaidReport });

  function apply(e: FormEvent) {
    e.preventDefault();
    if (draft.from && draft.to && draft.from > draft.to) return setRangeError('The From date must be on or before the To date.');
    setRangeError('');
    setApplied(draft);
  }

  return (
    <div className="reports">
      <h1>Reports</h1>
      <section aria-labelledby="r-sum">
        <h2 id="r-sum">Summary</h2>
        <label htmlFor="r-period">Period </label>
        <select id="r-period" value={period} onChange={(e) => setPeriod(e.target.value as ReportPeriod)}>
          {PERIODS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <QueryView q={summary} label="summary" render={(d) => (
          <>
            <p className="muted">{PERIOD_LABEL[d.period] ?? d.period}: {range(d.from, d.to)}</p>
            <dl className="cards">
              {([
                ['Bills confirmed', String(d.bills_confirmed)], ['Sales total', formatRs(d.sales_total)], ['Discounts given', formatRs(d.discount_total)],
                ['Money received', formatRs(d.money_received)], ['Unpaid (all customers)', formatRs(d.unpaid_total_all_customers)],
                ['Payments waiting to be checked', String(d.pending_payment_checks)],
                ['Stock alerts', `Low ${d.stock_alerts.low}, out ${d.stock_alerts.out}, not counted yet ${d.stock_alerts.unknown}`],
              ] as const).map(([k, v]) => <div className="card" key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
            </dl>
          </>
        )} />
      </section>

      <form className="rangeform" onSubmit={apply} role="search" aria-label="Date range for daily sales and top products">
        <div><label htmlFor="r-from">From date</label><input id="r-from" type="date" value={draft.from} onChange={(e) => setDraft({ ...draft, from: e.target.value })} /></div>
        <div><label htmlFor="r-to">To date</label><input id="r-to" type="date" value={draft.to} onChange={(e) => setDraft({ ...draft, to: e.target.value })} /></div>
        <button className="btn" type="submit">Apply</button>
        {rangeError && <p role="alert" className="err">{rangeError}</p>}
      </form>

      <section aria-labelledby="r-days">
        <h2 id="r-days">Daily sales</h2>
        <QueryView q={days} label="daily sales" render={(d) => d.days.length === 0
          ? <EmptyState title="No daily sales to show." hint="Try a different date range." />
          : <><p className="muted">{range(d.from, d.to)}</p><SalesChart data={d} /></>} />
      </section>

      <section aria-labelledby="r-top">
        <h2 id="r-top">Top products</h2>
        <QueryView q={top} label="top products" render={(d: TopProducts) => d.items.length === 0
          ? <EmptyState title="No products sold in this range." />
          : <DataTable<TopProducts['items'][number]> caption="Top products" rowKey={(r) => r.product_id} rows={d.items} columns={[
              { key: 'p', header: 'Product', cell: (r) => <span dir="auto">{r.display_name}</span> },
              { key: 'q', header: 'Quantity sold', cell: (r) => <span>{r.quantity}</span> },
              { key: 's', header: 'Sales total', cell: (r) => <span>{formatRs(r.sales_total)}</span> },
            ]} />} />
      </section>

      <section aria-labelledby="r-unpaid">
        <h2 id="r-unpaid">Unpaid by customer</h2>
        <QueryView q={unpaid} label="unpaid balances" render={(d: UnpaidReport) => d.items.length === 0
          ? <EmptyState title="No customers owe money." />
          : <>
              <p>Total unpaid: <strong>{formatRs(d.total)}</strong></p>
              <DataTable<UnpaidReport['items'][number]> caption="Unpaid by customer" rowKey={(r) => r.customer.id} rows={d.items} columns={[
                { key: 'c', header: 'Customer', cell: (r) => <Link to={`/customers/${r.customer.id}`} dir="auto">{r.customer.name}</Link> },
                { key: 't', header: 'Type', cell: (r) => <span>{r.customer_type === 'shop' ? 'Shop' : r.customer_type === 'regular' ? 'Regular' : r.customer_type}</span> },
                { key: 'b', header: 'Balance', cell: (r) => <span>{formatRs(r.balance)}</span> },
                { key: 'o', header: 'Oldest unpaid bill', cell: (r) => <span>{r.oldest_unpaid_bill_no ? `Bill #${r.oldest_unpaid_bill_no}` : '—'}{r.oldest_unpaid_since ? `, since ${formatDay(r.oldest_unpaid_since)}` : ''}</span> },
              ]} />
            </>} />
      </section>
    </div>
  );
}
