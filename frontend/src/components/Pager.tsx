import { ChevronLeftIcon, ChevronRightIcon } from './Icons';

export function Pager({ page, total, pageSize, onChange }: { page: number; total: number; pageSize: number; onChange: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav className="pager" aria-label="Pages">
      <button type="button" className="btn sec pager-btn" disabled={page <= 1} onClick={() => onChange(page - 1)}>
        <ChevronLeftIcon size={16} />
        <span>Previous</span>
      </button>
      <span className="pager-status" aria-live="polite">Page {page} of {pages}</span>
      <button type="button" className="btn sec pager-btn" disabled={page >= pages} onClick={() => onChange(page + 1)}>
        <span>Next</span>
        <ChevronRightIcon size={16} />
      </button>
    </nav>
  );
}
