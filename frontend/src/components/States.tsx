import type { ReactNode } from 'react';
import { AlertCircleIcon, InboxIcon } from './Icons';

export const LoadingState = ({ label = 'Loading' }: { label?: string }) => (
  <div role="status" className="state-loading">
    <p className="muted loading-text">{label}…</p>
    <div className="skeleton-grid" aria-hidden="true">
      <span className="skeleton skeleton-line short" />
      <span className="skeleton skeleton-line" />
      <span className="skeleton skeleton-line" />
    </div>
  </div>
);

export const EmptyState = ({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) => (
  <div className="state state-empty">
    <span className="state-icon" aria-hidden="true"><InboxIcon size={24} /></span>
    <h2>{title}</h2>
    {hint && <p className="muted">{hint}</p>}
    {action && <div className="state-action">{action}</div>}
  </div>
);

export const ErrorState = ({ message, onRetry }: { message: string; onRetry: () => void }) => (
  <div role="alert" className="state state-error">
    <span className="state-icon error" aria-hidden="true"><AlertCircleIcon size={22} /></span>
    <p>{message}</p>
    <button type="button" className="btn sec" onClick={onRetry}>Try again</button>
  </div>
);
