import { describeError } from '../../lib/errors';
import { useRef, useState, type FormEvent } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import type { Bill } from '../../api/schemas';
import { deliverBill, fetchBillPdf, listBills } from '../../api/services';
import { DataTable } from '../../components/DataTable';
import { CheckIcon, FileTextIcon, SearchIcon } from '../../components/Icons';
import { Pager } from '../../components/Pager';
import { RefreshButton } from '../../components/RefreshButton';
import { EmptyState, ErrorState, LoadingState } from '../../components/States';
import { formatDate, formatRs } from '../../lib/format';

type Pairs = readonly (readonly [string, string])[];
const STATUS: Pairs = [['', 'All'], ['draft', 'Draft'], ['sent', 'Sent'], ['confirmed', 'Confirmed'], ['cancelled', 'Cancelled'], ['expired', 'Expired']];
const PAYMENT: Pairs = [['', 'All'], ['unpaid', 'Unpaid'], ['partial', 'Partly paid'], ['paid', 'Paid']];
const DELIVERY: Pairs = [['', 'All'], ['true', 'Delivered'], ['false', 'Not delivered']];
const STATUS_LABEL: Record<Bill['status'], string> = { draft: 'Draft', sent: 'Sent', confirmed: 'Confirmed', cancelled: 'Cancelled', expired: 'Expired' };
const STATUS_TONE: Record<Bill['status'], string> = { draft: 'plain', sent: 'plain', confirmed: 'ok', cancelled: 'bad', expired: 'warn' };
const PAY_LABEL = { unpaid: 'Unpaid', partial: 'Partly paid', paid: 'Paid' } as const;
const PAY_TONE = { unpaid: 'warn', partial: 'warn', paid: 'ok' } as const;
const blank = { search: '', status: '', payment: '', delivered: '', from: '', to: '' };
const options = (p: Pairs) => p.map(([v, l]) => <option key={v} value={v}>{l}</option>);

export function OrdersPage() {
  const [draft, setDraft] = useState(blank);
  const [applied, setApplied] = useState(blank);
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState<string | null>(null);
  const [rowErr, setRowErr] = useState<Record<number, string>>({});
  const [note, setNote] = useState('');
  const qc = useQueryClient();
  const results = useRef<HTMLHeadingElement>(null);
  const q = useQuery({
    queryKey: ['bills', applied, page],
    queryFn: () => listBills({
      search: applied.search || undefined, status: applied.status || undefined, payment_status: applied.payment || undefined,
      delivered: applied.delivered === '' ? undefined : applied.delivered === 'true',
      from: applied.from || undefined, to: applied.to || undefined, page,
    }),
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
  });
  const filtered = Object.values(applied).some(Boolean);
  const set = (k: keyof typeof blank) => (e: { target: { value: string } }) => setDraft({ ...draft, [k]: e.target.value });
  const apply = (e: FormEvent) => { e.preventDefault(); setApplied(draft); setPage(1); results.current?.focus(); };
  const clearFilters = () => { setDraft(blank); setApplied(blank); setPage(1); results.current?.focus(); };
  const label = (b: Bill) => (b.bill_no ? `${b.bill_no}` : `draft ${b.id}`);
  const fail = (id: number, e: unknown) => setRowErr((r) => ({ ...r, [id]: describeError(e) }));

  async function openPdf(b: Bill) {
    setBusy(`p${b.id}`); setRowErr((r) => ({ ...r, [b.id]: '' }));
    const w = window.open('about:blank', '_blank'); // opened first so the click is not treated as a blocked popup
    if (w) w.opener = null;
    try {
      const url = URL.createObjectURL(await fetchBillPdf(b.id));
      if (w) w.location.href = url;
      else { const a = document.createElement('a'); a.href = url; a.download = `bill-${label(b)}.pdf`; a.click(); }
      setTimeout(() => URL.revokeObjectURL?.(url), 60_000);
    } catch (e) { w?.close(); fail(b.id, e); } finally { setBusy(null); }
  }

  async function markDelivered(b: Bill) {
    setBusy(`d${b.id}`); setRowErr((r) => ({ ...r, [b.id]: '' })); setNote('');
    try {
      await deliverBill(b.id);
      await qc.invalidateQueries({ queryKey: ['bills'] });
      setNote(`Bill ${label(b)} marked delivered.`);
    } catch (e) { fail(b.id, e); } finally { setBusy(null); }
  }

  return (
    <section className="orders-page">
      <div className="pagehead orders-head">
        <div>
          <h1>Orders</h1>
          <p className="page-subtitle">Track bills, payment status, deliveries, and downloadable PDFs.</p>
        </div>
        <div className="actions">
          <RefreshButton isFetching={q.isFetching} isPending={q.isPending} onClick={() => void q.refetch()} label="Refresh orders" />
        </div>
      </div>

      <form className="filters orders-filters" onSubmit={apply} role="search">
        <div className="filter-field filter-field-search">
          <label htmlFor="o-search">Search bill number or customer</label>
          <div className="input-icon-wrap">
            <SearchIcon size={16} className="input-icon" />
            <input id="o-search" placeholder="e.g. #12 or customer" value={draft.search} onChange={set('search')} />
          </div>
        </div>
        <div className="filter-field">
          <label htmlFor="o-status">Bill status</label>
          <select id="o-status" value={draft.status} onChange={set('status')}>{options(STATUS)}</select>
        </div>
        <div className="filter-field">
          <label htmlFor="o-pay">Payment</label>
          <select id="o-pay" value={draft.payment} onChange={set('payment')}>{options(PAYMENT)}</select>
        </div>
        <div className="filter-field">
          <label htmlFor="o-del">Delivery</label>
          <select id="o-del" value={draft.delivered} onChange={set('delivered')}>{options(DELIVERY)}</select>
        </div>
        <div className="filter-field">
          <label htmlFor="o-from">From date</label>
          <input id="o-from" type="date" value={draft.from} onChange={set('from')} />
        </div>
        <div className="filter-field">
          <label htmlFor="o-to">To date</label>
          <input id="o-to" type="date" value={draft.to} onChange={set('to')} />
        </div>
        <div className="filter-actions">
          <button className="btn" type="submit">Apply</button>
          {filtered && (
            <button className="btn sec" type="button" onClick={clearFilters}>Clear filters</button>
          )}
        </div>
      </form>

      <div role="status">
        {note && (
          <p className="okmsg orders-note">
            <CheckIcon size={16} className="orders-note-icon" />
            <span>{note}</span>
          </p>
        )}
      </div>

      <h2 ref={results} tabIndex={-1} className="sr-only">Results</h2>
      {q.isPending && <LoadingState label="Loading orders" />}
      {q.isError && <ErrorState message={describeError(q.error)} onRetry={() => void q.refetch()} />}
      {q.data && q.data.items.length === 0 && (
        <EmptyState
          title={filtered ? 'No orders match these filters.' : 'No orders yet.'}
          hint={filtered ? 'Change or clear the filters to see more orders.' : undefined}
          action={filtered ? <button type="button" className="btn sec" onClick={clearFilters}>Clear filters</button> : undefined}
        />
      )}
      {q.data && q.data.items.length > 0 && (
        <>
          <p className="orders-meta muted">
            Showing <span className="tabular">{q.data.items.length}</span> of <span className="tabular">{q.data.total}</span> {q.data.total === 1 ? 'order' : 'orders'}
            {filtered ? ' (filtered)' : ''}
          </p>
          <DataTable<Bill> caption="Bills" rowKey={(b) => b.id} rows={q.data.items} columns={[
            {
              key: 'bill',
              header: 'Bill',
              cell: (b) => (
                <span className="orders-bill-cell">
                  <strong className="orders-bill-no tabular">{b.bill_no ? `#${b.bill_no}` : 'Draft'}</strong>
                  <span className="orders-bill-date muted tabular">{formatDate(b.created_at)}</span>
                </span>
              ),
            },
            {
              key: 'cust',
              header: 'Customer',
              cell: (b) => <span className="orders-customer" dir="auto">{b.customer?.name ?? 'No customer'}</span>,
            },
            {
              key: 'contact',
              header: 'Customer Contact',
              cell: (b) => (b.customer?.phone
                ? <span className="orders-contact tabular nowrap" dir="ltr">{b.customer.phone}</span>
                : <span className="muted orders-na">Not provided</span>),
            },
            {
              key: 'total',
              header: 'Total',
              cell: (b) => (
                <span className="orders-total-cell">
                  <span className="orders-total-amount tabular">{formatRs(b.total)}</span>
                  {b.status === 'confirmed' && b.due > 0 && (
                    <span className="orders-due muted tabular"> (due {formatRs(b.due)})</span>
                  )}
                </span>
              ),
            },
            {
              key: 'status',
              header: 'Status',
              cell: (b) => (
                <span className="badge-group">
                  <span className={`badge ${STATUS_TONE[b.status]}`}>{STATUS_LABEL[b.status]}</span>
                  {b.needs_review && <span className="badge warn">Needs review</span>}
                </span>
              ),
            },
            {
              key: 'pay',
              header: 'Payment',
              cell: (b) => (b.payment_status
                ? <span className={`badge ${PAY_TONE[b.payment_status]}`}>{PAY_LABEL[b.payment_status]}</span>
                : <span className="muted orders-na">Not applicable</span>),
            },
            {
              key: 'del',
              header: 'Delivery',
              cell: (b) => <span className={`badge ${b.is_delivered ? 'ok' : 'plain'}`}>{b.is_delivered ? 'Delivered' : 'Not delivered'}</span>,
            },
            {
              key: 'act',
              header: 'Actions',
              cell: (b) => (
                <div className="actions orders-actions">
                  <button
                    type="button"
                    className="btn sec orders-btn"
                    disabled={busy === `p${b.id}`}
                    aria-label={`Open PDF for bill ${label(b)}`}
                    onClick={() => void openPdf(b)}
                  >
                    <FileTextIcon size={15} />
                    <span>{busy === `p${b.id}` ? 'Opening…' : 'Open PDF'}</span>
                  </button>
                  {b.status === 'confirmed' && !b.is_delivered && (
                    <button
                      type="button"
                      className="btn orders-btn"
                      disabled={busy === `d${b.id}`}
                      aria-label={`Mark delivered for bill ${label(b)}`}
                      onClick={() => void markDelivered(b)}
                    >
                      <CheckIcon size={15} />
                      <span>{busy === `d${b.id}` ? 'Saving…' : 'Mark delivered'}</span>
                    </button>
                  )}
                  {rowErr[b.id] && <p role="alert" className="err">{rowErr[b.id]}</p>}
                </div>
              ),
            },
          ]} />
          <Pager page={page} total={q.data.total} pageSize={q.data.page_size} onChange={(p) => { setPage(p); results.current?.focus(); }} />
        </>
      )}
    </section>
  );
}
