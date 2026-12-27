import { useRef, useState, type FormEvent } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import type { KhataEntry, ReminderLinkResponse } from '../../api/schemas';
import { getCustomer, getCustomerKhata, getCustomerReminderLink } from '../../api/services';
import { DataTable } from '../../components/DataTable';
import { RefreshButton } from '../../components/RefreshButton';
import { EmptyState, ErrorState, LoadingState } from '../../components/States';
import { isSafeWhatsAppUrl } from '../../lib/csv';
import { describeError } from '../../lib/errors';
import { formatDate, formatRs } from '../../lib/format';

const CONSENT_STATUS_LABEL: Record<string, string> = {
  opted_in: 'Opted in',
  opted_out: 'Opted out',
  pending: 'Pending',
  unknown: 'Unknown',
};
const CONSENT_METHOD_LABEL: Record<string, string> = {
  contact_card: 'contact card',
  dashboard: 'dashboard',
  whatsapp: 'WhatsApp',
  import: 'import',
  paper: 'paper',
};
function formatConsent(consent: { status: string; method: string }): string {
  const rawStatus = consent.status.replace(/_/g, ' ');
  const status = CONSENT_STATUS_LABEL[consent.status] ?? (rawStatus.charAt(0).toUpperCase() + rawStatus.slice(1));
  const method = CONSENT_METHOD_LABEL[consent.method] ?? consent.method.replace(/_/g, ' ');
  return `${status} (${method})`;
}

export function CustomerDetailPage() {
  const { id } = useParams();
  const customerId = Number(id);
  const validId = Number.isFinite(customerId) && customerId > 0;
  const location = useLocation();
  const flashNote = (location.state as { note?: string } | null)?.note ?? '';

  const [draftDates, setDraftDates] = useState({ from: '', to: '' });
  const [appliedDates, setAppliedDates] = useState({ from: '', to: '' });
  const [dateErr, setDateErr] = useState('');
  const [reminderBusy, setReminderBusy] = useState(false);
  const [reminderErr, setReminderErr] = useState('');
  const [reminder, setReminder] = useState<ReminderLinkResponse | null>(null);
  const ledgerHeading = useRef<HTMLHeadingElement>(null);

  const cust = useQuery({
    queryKey: ['customer', customerId],
    queryFn: () => getCustomer(customerId),
    enabled: validId,
  });

  const khata = useQuery({
    queryKey: ['khata', customerId, appliedDates],
    queryFn: () => getCustomerKhata(customerId, {
      from: appliedDates.from || undefined,
      to: appliedDates.to || undefined,
    }),
    enabled: validId,
  });

  function applyDates(e: FormEvent) {
    e.preventDefault();
    if (draftDates.from && draftDates.to && draftDates.from > draftDates.to) {
      setDateErr('The From date must be on or before the To date.');
      return;
    }
    setDateErr('');
    setAppliedDates(draftDates);
    ledgerHeading.current?.focus();
  }

  function clearDates() {
    const empty = { from: '', to: '' };
    setDraftDates(empty);
    setAppliedDates(empty);
    setDateErr('');
    ledgerHeading.current?.focus();
  }

  async function sendReminder() {
    setReminderBusy(true);
    setReminderErr('');
    const w = window.open('about:blank', '_blank');
    if (w) w.opener = null;
    try {
      const res = await getCustomerReminderLink(customerId);
      if (!isSafeWhatsAppUrl(res.wa_me_link)) {
        w?.close();
        setReminderErr('The server returned an unexpected reminder link.');
        return;
      }
      setReminder(res);
      if (w) w.location.href = res.wa_me_link;
    } catch (err) {
      w?.close();
      setReminderErr(describeError(err, 'build the WhatsApp reminder link'));
    } finally {
      setReminderBusy(false);
    }
  }

  if (!validId) {
    return (
      <section>
        <Link className="link back" to="/customers">← Customers</Link>
        <p role="alert" className="err">Invalid customer ID.</p>
      </section>
    );
  }
  if (cust.isPending) {
    return (
      <section>
        <Link className="link back" to="/customers">← Customers</Link>
        <LoadingState label="Loading customer" />
      </section>
    );
  }
  if (cust.isError) {
    return (
      <section>
        <Link className="link back" to="/customers">← Customers</Link>
        <ErrorState message={describeError(cust.error)} onRetry={() => void cust.refetch()} />
      </section>
    );
  }

  const c = cust.data;
  const hasPhone = Boolean(c.phone);
  const owesMoney = c.balance > 0;
  const reminderDisabledReason = !hasPhone
    ? 'Disabled: this customer has no phone number on file.'
    : !owesMoney
      ? 'Disabled: this customer does not owe a balance.'
      : '';
  const dateFiltered = Boolean(appliedDates.from || appliedDates.to);

  return (
    <section className="customers-page">
      <Link className="link back" to="/customers">← Customers</Link>
      <div role="status">{flashNote && <p className="okmsg">{flashNote}</p>}</div>

      <div className="pagehead">
        <div className="customer-title-row">
          <h1 dir="auto">{c.name}</h1>
          <span className="badge plain">{c.customer_type === 'shop' ? 'Shop' : 'Regular'}</span>
        </div>
        <div className="actions">
          <RefreshButton
            isFetching={cust.isFetching || khata.isFetching}
            isPending={cust.isPending}
            onClick={() => { void cust.refetch(); void khata.refetch(); }}
            label="Refresh customer and khata"
          />
        </div>
      </div>

      <div className="card">
        <dl className="kv">
          {c.business_name && <div><dt>Business</dt><dd dir="auto">{c.business_name}</dd></div>}
          <div><dt>Phone</dt><dd>{c.phone ?? 'No phone on file'}</dd></div>
          <div><dt>Area</dt><dd dir="auto">{c.area ?? '—'}</dd></div>
          <div>
            <dt>Balance</dt>
            <dd>
              <span className={`badge ${owesMoney ? 'warn' : 'ok'}`}>
                {owesMoney ? `Owes ${formatRs(c.balance)}` : formatRs(0)}
              </span>
            </dd>
          </div>
          {c.default_discount_pct != null && <div><dt>Default discount</dt><dd>{c.default_discount_pct}%</dd></div>}
          <div>
            <dt>WhatsApp consent</dt>
            <dd>{c.consent ? formatConsent(c.consent) : 'Not recorded'}</dd>
          </div>
          {c.notes && <div><dt>Notes</dt><dd dir="auto">{c.notes}</dd></div>}
        </dl>
      </div>

      <div className={`card reminder-card${!reminderDisabledReason ? ' is-ready' : ''}`}>
        <h2>WhatsApp payment reminder</h2>
        <div className="actions reminder-actions">
          <button
            type="button"
            className="btn"
            disabled={Boolean(reminderDisabledReason) || reminderBusy}
            onClick={() => void sendReminder()}
          >
            {reminderBusy ? 'Preparing link…' : 'Send reminder on WhatsApp'}
          </button>
          {reminder && isSafeWhatsAppUrl(reminder.wa_me_link) && (
            <a className="btn sec" href={reminder.wa_me_link} target="_blank" rel="noopener noreferrer">
              Open in WhatsApp
            </a>
          )}
        </div>
        {reminderDisabledReason && <p className="muted">{reminderDisabledReason}</p>}
        {reminderErr && <p role="alert" className="err">{reminderErr}</p>}
        {reminder && (
          <div role="status">
            <p className="muted">Message prepared by server:</p>
            <p className="quote" dir="auto">{reminder.text}</p>
          </div>
        )}
      </div>

      <h2 ref={ledgerHeading} tabIndex={-1}>Khata ledger</h2>
      <form className="filters orders-filters khata-filters" onSubmit={applyDates} role="search">
        <div className="filter-field">
          <label htmlFor="k-from">From date</label>
          <input id="k-from" type="date" value={draftDates.from} onChange={(e) => setDraftDates({ ...draftDates, from: e.target.value })} />
        </div>
        <div className="filter-field">
          <label htmlFor="k-to">To date</label>
          <input id="k-to" type="date" value={draftDates.to} onChange={(e) => setDraftDates({ ...draftDates, to: e.target.value })} />
        </div>
        <div className="filter-actions">
          <button className="btn" type="submit">Apply</button>
          {dateFiltered && <button className="btn sec" type="button" onClick={clearDates}>Clear</button>}
        </div>
      </form>
      {dateErr && <p role="alert" className="err">{dateErr}</p>}

      {khata.isPending && <LoadingState label="Loading khata ledger" />}
      {khata.isError && <ErrorState message={describeError(khata.error)} onRetry={() => void khata.refetch()} />}
      {khata.data && khata.data.entries.length === 0 && (
        <EmptyState
          title={dateFiltered ? 'No khata entries in this date range.' : 'No khata entries yet.'}
          hint={dateFiltered ? 'Clear the date filter to view all entries.' : undefined}
        />
      )}
      {khata.data && khata.data.entries.length > 0 && (
        <DataTable<KhataEntry>
          caption="Khata entries"
          rowKey={(e) => e.id}
          rows={khata.data.entries}
          columns={[
            { key: 'date', header: 'Date', cell: (e) => <span>{formatDate(e.entry_at)}</span> },
            { key: 'type', header: 'Type', cell: (e) => <span className="badge plain">{e.entry_type === 'sale' ? 'Sale' : e.entry_type === 'payment' ? 'Payment' : e.entry_type}</span> },
            { key: 'desc', header: 'Details', cell: (e) => <span dir="auto">{e.description}</span> },
            { key: 'dr', header: 'Debit', cell: (e) => <span>{e.debit > 0 ? formatRs(e.debit) : '—'}</span> },
            { key: 'cr', header: 'Credit', cell: (e) => <span>{e.credit > 0 ? formatRs(e.credit) : '—'}</span> },
            { key: 'bal', header: 'Balance', cell: (e) => <strong>{formatRs(e.running_balance)}</strong> },
          ]}
        />
      )}
    </section>
  );
}

