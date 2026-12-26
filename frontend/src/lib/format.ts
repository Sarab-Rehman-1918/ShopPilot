import type { Product } from '../api/schemas';

export const formatRs = (n: number) => `Rs ${new Intl.NumberFormat('en-PK', { maximumFractionDigits: 2 }).format(n)}`;

// "Not counted yet" (unknown) is deliberately different from 0 (out) and from services (not_tracked).
export function stockLabel(p: Pick<Product, 'stock_status' | 'stock_qty'>): { text: string; tone: 'ok' | 'warn' | 'bad' | 'plain' } {
  switch (p.stock_status) {
    case 'ok': return { text: `${p.stock_qty ?? 0} in stock`, tone: 'ok' };
    case 'low': return { text: `Low: ${p.stock_qty ?? 0} left`, tone: 'warn' };
    case 'out': return { text: 'Out of stock', tone: 'bad' };
    case 'unknown': return { text: 'Not counted yet', tone: 'plain' };
    case 'not_tracked': return { text: 'Not tracked', tone: 'plain' };
  }
}

export const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString('en-GB', { timeZone: 'Asia/Karachi', day: 'numeric', month: 'short', year: 'numeric' });

// For date-only values such as "2026-12-07": no time-zone shift. Anything else is shown as received.
export function formatDay(d: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(d);
  if (!m) return d;
  return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])).toLocaleDateString('en-GB', { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric' });
}
