import { useId, useState } from 'react';
import type { SalesByDay } from '../../api/schemas';
import { DataTable } from '../../components/DataTable';
import { formatDay, formatRs } from '../../lib/format';

type Row = SalesByDay['days'][number] & { i: number };

// Lightweight SVG bars. Bar heights are scaled to the largest server value (display only, no totals are computed).
export function SalesChart({ data }: { data: SalesByDay }) {
  const [asTable, setAsTable] = useState(false);
  const id = useId();
  const { days } = data;
  const max = Math.max(0, ...days.map((d) => d.sales_total));
  const W = 600, H = 220, top = 26, bottom = 30, side = 10;
  const plotH = H - top - bottom;
  const slot = (W - side * 2) / Math.max(1, days.length);
  const every = Math.ceil(days.length / 8);
  return (
    <div>
      <div className="chart-toolbar">
        <span className="chart-legend">
          <span className="chart-swatch" aria-hidden="true" />
          <span>Daily sales total (PKR)</span>
        </span>
        <button type="button" className="btn sec chart-toggle" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>Table view</button>
      </div>
      {asTable ? (
        <DataTable<Row> caption="Daily sales" rowKey={(r) => r.i} rows={days.map((d, i) => ({ ...d, i }))} columns={[
          { key: 'date', header: 'Date', cell: (r) => <span className="tabular">{formatDay(r.date)}</span> },
          { key: 'bills', header: 'Bills', cell: (r) => <span className="tabular">{r.bills}</span> },
          { key: 'sales', header: 'Sales total', cell: (r) => <span className="tabular orders-total-amount">{formatRs(r.sales_total)}</span> },
        ]} />
      ) : (
        <div className="chart-scroll">
          <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-t`}>
            <title id={`${id}-t`}>{`Bar chart of daily sales from ${formatDay(data.from)} to ${formatDay(data.to)}. Turn on Table view for the exact values.`}</title>
            <text x={side} y={14}>{formatRs(max)}</text>
            <line x1={side} x2={W - side} y1={top} y2={top} stroke="currentColor" opacity=".1" strokeDasharray="3 3" />
            <line x1={side} x2={W - side} y1={top + plotH / 2} y2={top + plotH / 2} stroke="currentColor" opacity=".1" strokeDasharray="3 3" />
            <line x1={side} x2={W - side} y1={H - bottom} y2={H - bottom} stroke="currentColor" opacity=".3" />
            {days.map((d, i) => {
              const h = max > 0 ? (d.sales_total / max) * plotH : 0;
              const x = side + i * slot + slot * 0.15;
              return (
                <g key={d.date}>
                  <rect className="bar" x={x} y={H - bottom - h} width={slot * 0.7} height={h} rx={3}><title>{`${formatDay(d.date)}: ${formatRs(d.sales_total)}, ${d.bills} bills`}</title></rect>
                  {i % every === 0 && <text x={x + slot * 0.35} y={H - 10} textAnchor="middle">{formatDay(d.date).replace(/ \d{4}$/, '')}</text>}
                </g>
              );
            })}
          </svg>
        </div>
      )}
      {days.every((d) => d.sales_total === 0) && <p className="muted">No sales recorded in this range.</p>}
    </div>
  );
}
