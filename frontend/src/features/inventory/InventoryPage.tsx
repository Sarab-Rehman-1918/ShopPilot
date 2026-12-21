import { describeError } from '../../lib/errors';
import { useRef, useState, type FormEvent } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { listCategories, listProducts } from '../../api/services';
import type { Product } from '../../api/schemas';
import { DataTable } from '../../components/DataTable';
import { Pager } from '../../components/Pager';
import { EmptyState, ErrorState, LoadingState } from '../../components/States';
import { formatRs, stockLabel } from '../../lib/format';

// Values are the documented stock_status filter values; what "low" includes is unclear in the samples.
const STOCK = [['', 'All stock'], ['ok', 'In stock'], ['low', 'Low'], ['out', 'Out of stock'], ['unknown', 'Not counted yet']] as const;

export function InventoryPage() {
  const location = useLocation();
  const flashNote = (location.state as { note?: string } | null)?.note ?? '';
  const [draft, setDraft] = useState({ search: '', category: '', stock: '' });
  const [applied, setApplied] = useState(draft);
  const [page, setPage] = useState(1);
  const results = useRef<HTMLHeadingElement>(null);
  const cats = useQuery({ queryKey: ['categories'], queryFn: listCategories, staleTime: Infinity });
  const q = useQuery({
    queryKey: ['products', applied, page],
    queryFn: () => listProducts({
      search: applied.search || undefined, category_id: applied.category ? Number(applied.category) : undefined,
      stock_status: applied.stock || undefined, page,
    }),
  });
  const filtered = Boolean(applied.search || applied.category || applied.stock);
  const apply = (e: FormEvent) => { e.preventDefault(); setApplied(draft); setPage(1); results.current?.focus(); };
  const clearFilters = () => {
    const empty = { search: '', category: '', stock: '' };
    setDraft(empty);
    setApplied(empty);
    setPage(1);
    results.current?.focus();
  };

  return (
    <section>
      <div className="pagehead">
        <h1>Inventory</h1>
        <div className="actions">
          <Link className="btn" to="/inventory/new">Add product</Link>
          <Link className="btn sec" to="/inventory/import">Import CSV</Link>
        </div>
      </div>
      <div role="status">{flashNote && <p className="okmsg">{flashNote}</p>}</div>
      <form className="filters" onSubmit={apply} role="search">
        <label htmlFor="inv-search">Search brand, model or name</label>
        <input id="inv-search" value={draft.search} onChange={(e) => setDraft({ ...draft, search: e.target.value })} />
        <label htmlFor="inv-cat">Category</label>
        <select id="inv-cat" value={draft.category} onChange={(e) => setDraft({ ...draft, category: e.target.value })}>
          <option value="">All categories</option>
          {cats.data?.items.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <label htmlFor="inv-stock">Stock</label>
        <select id="inv-stock" value={draft.stock} onChange={(e) => setDraft({ ...draft, stock: e.target.value })}>
          {STOCK.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <button className="btn" type="submit">Apply</button>
      </form>
      <h2 ref={results} tabIndex={-1} className="sr-only">Results</h2>
      {q.isPending && <LoadingState label="Loading products" />}
      {q.isError && <ErrorState message={describeError(q.error)} onRetry={() => void q.refetch()} />}
      {q.data && q.data.items.length === 0 && (
        <EmptyState
          title={filtered ? 'No products match these filters.' : 'No products yet.'}
          hint={filtered ? 'Change or clear the filters.' : 'Add a product or import a CSV.'}
          action={filtered ? <button type="button" className="btn sec" onClick={clearFilters}>Clear filters</button> : undefined}
        />
      )}
      {q.data && q.data.items.length > 0 && (
        <>
          <DataTable<Product> caption="Products" rowKey={(p) => p.id} rows={q.data.items} columns={[
            { key: 'name', header: 'Product', cell: (p) => <span><strong dir="auto">{p.display_name}</strong><span className="muted" dir="auto"> {[p.brand, p.model, p.variant].filter(Boolean).join(', ')}</span></span> },
            { key: 'price', header: 'Price', cell: (p) => <span>{formatRs(p.retail_price)}</span> },
            { key: 'stock', header: 'Stock', cell: (p) => { const s = stockLabel(p); return <span className={`badge ${s.tone}`}>{s.text}</span>; } },
            { key: 'act', header: 'Actions', cell: (p) => <Link className="link" to={`/inventory/${p.id}/edit`} aria-label={`Edit ${p.display_name}`}>Edit</Link> },
          ]} />
          <Pager page={page} total={q.data.total} pageSize={q.data.page_size} onChange={(p) => { setPage(p); results.current?.focus(); }} />
        </>
      )}
    </section>
  );
}
