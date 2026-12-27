import { useId, useState } from 'react';
import type { SalesByDay } from '../../api/schemas';
import { DataTable } from '../../components/DataTable';
import { formatDay, formatRs } from '../../lib/format';

type Row = SalesByDay['days'][number] & { i: number };

function computeTicks(maxVal: number): { max: number; ticks: number[] } {
  if (maxVal <= 0) return { max: 100, ticks: [0, 25, 50, 75, 100] };
  const roughStep = maxVal / 4;
  const mag = 10 ** Math.floor(Math.log10(roughStep));
  const norm = roughStep / mag;
  let step: number;
  if (norm <= 1) step = 1 * mag;
  else if (norm <= 2) step = 2 * mag;
  else if (norm <= 2.5) step = 2.5 * mag;
  else if (norm <= 5) step = 5 * mag;
  else step = 10 * mag;
  const max = step * 4;
  return { max, ticks: [0, step, step * 2, step * 3, max] };
}

function formatCompactRs(n: number): string {
  if (n === 0) return 'Rs 0';
  if (n >= 1_000_000) {
    const v = n / 1_000_000;
    return `Rs ${Number.isInteger(v) ? v : v.toFixed(1).replace(/\.0$/, '')}M`;
  }
  if (n >= 10_000) {
    const v = n / 1_000;
    return `Rs ${Number.isInteger(v) ? v : v.toFixed(1).replace(/\.0$/, '')}k`;
  }
  return formatRs(n);
}

const billWord = (n: number) => (n === 1 ? 'bill' : 'bills');

// Lightweight SVG bars. Bar heights are scaled to the largest server value (display only, no totals are computed).
export function SalesChart({ data }: { data: SalesByDay }) {
  const [asTable, setAsTable] = useState(false);
  const [hovered, setHovered] = useState<number | null>(null);
  const id = useId();
  const { days } = data;
  const rawMax = Math.max(0, ...days.map((d) => d.sales_total));
  const { max, ticks } = computeTicks(rawMax);
  const allZero = days.every((d) => d.sales_total === 0);

  const left = 72;
  const right = 20;
  const top = 26;
  const bottom = 36;
  const H = 260;
  const plotH = H - top - bottom;
  const W = Math.max(640, left + right + days.length * 36);
  const plotW = W - left - right;
  const slot = plotW / Math.max(1, days.length);
  const barW = Math.min(36, Math.max(8, slot * 0.56));
  const every = Math.max(1, Math.ceil(days.length / 8));
  const showValueLabels = days.length <= 10 && rawMax > 0;
  const activeDay = hovered !== null ? days[hovered] : null;
  const gradId = `${id}-bar-grad`;
  const titleId = `${id}-t`;

  return (
    <div className="chart-card">
      <div className="chart-toolbar">
        <div className="chart-toolbar-meta">
          <span className="chart-legend">
            <span className="chart-swatch" aria-hidden="true" />
            <span>Daily sales total (PKR)</span>
          </span>
          {!asTable && (
            <span className="chart-readout tabular">
              {activeDay
                ? `${formatDay(activeDay.date)}: ${formatRs(activeDay.sales_total)} (${activeDay.bills} ${billWord(activeDay.bills)})`
                : 'Hover a day for details'}
            </span>
          )}
        </div>
        <button
          type="button"
          className="btn sec chart-toggle"
          aria-pressed={asTable}
          onClick={() => setAsTable(!asTable)}
        >
          Table view
        </button>
      </div>
      {asTable ? (
        <div className="chart-table-wrap">
          <DataTable<Row> caption="Daily sales" rowKey={(r) => r.i} rows={days.map((d, i) => ({ ...d, i }))} columns={[
            { key: 'date', header: 'Date', cell: (r) => <span className="tabular">{formatDay(r.date)}</span> },
            { key: 'bills', header: 'Bills', cell: (r) => <span className="tabular">{r.bills}</span> },
            { key: 'sales', header: 'Sales total', cell: (r) => <span className="tabular orders-total-amount">{formatRs(r.sales_total)}</span> },
          ]} />
        </div>
      ) : (
        <div className="chart-scroll">
          <svg
            className="chart"
            viewBox={`0 0 ${W} ${H}`}
            role="img"
            aria-labelledby={titleId}
            onMouseLeave={() => setHovered(null)}
          >
            <title id={titleId}>{`Bar chart of daily sales from ${formatDay(data.from)} to ${formatDay(data.to)}. Turn on Table view for the exact values.`}</title>
            <defs>
              <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#4f46e5" />
                <stop offset="100%" stopColor="#3730a3" />
              </linearGradient>
            </defs>

            {ticks.map((tick) => {
              const y = H - bottom - (tick / max) * plotH;
              const isBase = tick === 0;
              return (
                <g key={tick}>
                  <line
                    className={isBase ? 'chart-axis-line' : 'chart-grid'}
                    x1={left}
                    x2={W - right}
                    y1={y}
                    y2={y}
                  />
                  <text className="chart-axis-label" x={left - 10} y={y + 4} textAnchor="end">
                    {formatCompactRs(tick)}
                  </text>
                </g>
              );
            })}

            {days.map((d, i) => {
              const slotX = left + i * slot;
              const x = slotX + (slot - barW) / 2;
              const h = rawMax > 0 && d.sales_total > 0 ? Math.max(4, (d.sales_total / max) * plotH) : 0;
              const barY = H - bottom - h;
              const isActive = hovered === i;
              const showTick = i % every === 0 || (days.length <= 10 && i === days.length - 1);
              return (
                <g
                  key={d.date}
                  className="chart-column"
                  onMouseEnter={() => setHovered(i)}
                >
                  <rect
                    className={isActive ? 'chart-hover-band is-active' : 'chart-hover-band'}
                    x={slotX + 2}
                    y={top}
                    width={Math.max(4, slot - 4)}
                    height={plotH}
                    rx={6}
                  />
                  {h > 0 ? (
                    <rect
                      className={isActive ? 'bar chart-bar is-active' : 'bar chart-bar'}
                      x={x}
                      y={barY}
                      width={barW}
                      height={h}
                      rx={4}
                      fill={`url(#${gradId})`}
                    />
                  ) : (
                    <rect
                      className="chart-bar-zero"
                      x={x}
                      y={H - bottom - 2}
                      width={barW}
                      height={2}
                      rx={1}
                    />
                  )}
                  {showValueLabels && d.sales_total > 0 && (
                    <text
                      className={isActive ? 'chart-value-label is-active' : 'chart-value-label'}
                      x={slotX + slot / 2}
                      y={barY - 8}
                      textAnchor="middle"
                    >
                      {formatCompactRs(d.sales_total)}
                    </text>
                  )}
                  {showTick && (
                    <text
                      className={isActive ? 'chart-axis-label is-active' : 'chart-axis-label'}
                      x={slotX + slot / 2}
                      y={H - 12}
                      textAnchor="middle"
                    >
                      {formatDay(d.date).replace(/ \d{4}$/, '')}
                    </text>
                  )}
                  <rect
                    className="chart-hit"
                    x={slotX}
                    y={top}
                    width={slot}
                    height={plotH + bottom - 8}
                    fill="transparent"
                  >
                    <title>{`${formatDay(d.date)}: ${formatRs(d.sales_total)}, ${d.bills} ${billWord(d.bills)}`}</title>
                  </rect>
                </g>
              );
            })}
          </svg>
        </div>
      )}
      {allZero && <p className="muted chart-empty-note">No sales recorded in this range.</p>}
    </div>
  );
}
