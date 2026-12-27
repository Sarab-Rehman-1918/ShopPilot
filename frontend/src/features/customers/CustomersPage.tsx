import { useRef, useState, type FormEvent } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import type { Customer } from '../../api/schemas';
import { listCustomers } from '../../api/services';
import { DataTable } from '../../components/DataTable';
import { CheckIcon, SearchIcon } from '../../components/Icons';
import { Pager } from '../../components/Pager';
import { RefreshButton } from '../../components/RefreshButton';
import { EmptyState, ErrorState, LoadingState } from '../../components/States';
import { describeError } from '../../lib/errors';
import { formatRs } from '../../lib/format';

const TYPES = [['', 'All types'], ['regular', 'Regular'], ['shop', 'Shop']] as const;
const BALANCES = [['', 'All balances'], ['true', 'Owes money'], ['false', 'Settled']] as const;

export function CustomersPage() {
  const location = useLocation();
  const flashNote = (location.state as { note?: string } | null)?.note ?? '';
  const [draft, setDraft] = useState({ search: '', type: '', hasBalance: '' });
  const [applied, setApplied] = useState(draft);
  const [page, setPage] = useState(1);
  const results = useRef<HTMLHeadingElement>(null);

  const q = useQuery({
    queryKey: ['customers', applied, page],
    queryFn: () => listCustomers({
      search: applied.search || undefined,
      customer_type: applied.type || undefined,
      has_balance: applied.hasBalance === '' ? undefined : applied.hasBalance === 'true',
      page,
    }),
  });

  const filtered = Boolean(applied.search || applied.type || applied.hasBalance);
  const apply = (e: FormEvent) => { e.preventDefault(); setApplied(draft); setPage(1); results.current?.focus(); };
  const clearFilters = () => {
    const empty = { search: '', type: '', hasBalance: '' };
    setDraft(empty);
    setApplied(empty);
    setPage(1);
    results.current?.focus();
  };

  return (
    <section className="customers-page">
      <div className="pagehead">
        <div>
          <h1>Customers</h1>
          <p className="page-subtitle">Manage customers, balances, Khata ledgers, and WhatsApp reminders.</p>
        </div>
        <div className="actions">
          <RefreshButton isFetching={q.isFetching} isPending={q.isPending} onClick={() => void q.refetch()} label="Refresh customers" />
          <Link className="btn" to="/customers/new">Add customer</Link>
          <Link className="btn sec" to="/customers/import">Import CSV / vCard</Link>
        </div>
      </div>

      <div role="status">
        {flashNote && (
          <p className="okmsg orders-note">
            <CheckIcon size={16} className="orders-note-icon" />
            <span>{flashNote}</span>
          </p>
        )}
      </div>

      <form className="filters orders-filters inventory-filters" onSubmit={apply} role="search">
        <div className="filter-field filter-field-search">
          <label htmlFor="c-search">Search name, business or phone</label>
          <div className="input-icon-wrap">
            <SearchIcon size={16} className="input-icon" />
            <input
              id="c-search"
              placeholder="e.g. Usman, Gulberg, or +92..."
              value={draft.search}
              onChange={(e) => setDraft({ ...draft, search: e.target.value })}
            />
          </div>
        </div>
        <div className="filter-field">
          <label htmlFor="c-type-filter">Type</label>
          <select id="c-type-filter" value={draft.type} onChange={(e) => setDraft({ ...draft, type: e.target.value })}>
            {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </div>
        <div className="filter-field">
          <label htmlFor="c-bal-filter">Balance</label>
          <select id="c-bal-filter" value={draft.hasBalance} onChange={(e) => setDraft({ ...draft, hasBalance: e.target.value })}>
            {BALANCES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </div>
        <div className="filter-actions">
          <button className="btn" type="submit">Apply</button>
          {filtered && (
            <button className="btn sec" type="button" onClick={clearFilters}>Clear filters</button>
          )}
        </div>
      </form>

      <h2 ref={results} tabIndex={-1} className="sr-only">Results</h2>
      {q.isPending && <LoadingState label="Loading customers" />}
      {q.isError && <ErrorState message={describeError(q.error)} onRetry={() => void q.refetch()} />}
      {q.data && q.data.items.length === 0 && (
        <EmptyState
          title={filtered ? 'No customers match these filters.' : 'No customers yet.'}
          hint={filtered ? 'Change or clear the filters.' : 'Add a customer or import a CSV / vCard.'}
          action={filtered ? <button type="button" className="btn sec" onClick={clearFilters}>Clear filters</button> : undefined}
        />
      )}
      {q.data && q.data.items.length > 0 && (
        <>
          <p className="orders-meta muted">
            Showing <span className="tabular">{q.data.items.length}</span> of <span className="tabular">{q.data.total}</span> {q.data.total === 1 ? 'customer' : 'customers'}
            {filtered ? ' (filtered)' : ''}
          </p>
          <DataTable<Customer>
            caption="Customers"
            rowKey={(c) => c.id}
            rows={q.data.items}
            columns={[
              {
                key: 'name',
                header: 'Customer',
                cell: (c) => (
                  <span className="inv-product-cell">
                    <strong dir="auto">{c.name}</strong>
                    {(c.business_name || c.area) && (
                      <span className="muted inv-product-meta" dir="auto">
                        {[c.business_name, c.area].filter(Boolean).join(' · ')}
                      </span>
                    )}
                  </span>
                ),
              },
              {
                key: 'type',
                header: 'Type',
                cell: (c) => <span className="badge plain">{c.customer_type === 'shop' ? 'Shop' : 'Regular'}</span>,
              },
              {
                key: 'phone',
                header: 'Phone',
                cell: (c) => (c.phone ? <span className="tabular nowrap" dir="ltr">{c.phone}</span> : <span className="muted">Not provided</span>),
              },
              {
                key: 'balance',
                header: 'Balance',
                cell: (c) => (
                  <span className={`badge tabular ${c.balance > 0 ? 'warn' : 'ok'}`}>
                    {c.balance > 0 ? `Owes ${formatRs(c.balance)}` : formatRs(0)}
                  </span>
                ),
              },
              {
                key: 'act',
                header: 'Actions',
                cell: (c) => <Link className="btn sec inv-action-btn" to={`/customers/${c.id}`} aria-label={`View khata for ${c.name}`}>View khata</Link>,
              },
            ]}
          />
          <Pager page={page} total={q.data.total} pageSize={q.data.page_size} onChange={(p) => { setPage(p); results.current?.focus(); }} />
        </>
      )}
    </section>
  );
}

