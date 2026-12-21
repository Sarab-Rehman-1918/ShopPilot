import type { ReactNode } from 'react';

export const LoadingState = ({ label = 'Loading' }: { label?: string }) => (
  <p role="status" className="muted">{label}…</p>
);
export const EmptyState = ({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) => (
  <div className="state"><h2>{title}</h2>{hint && <p className="muted">{hint}</p>}{action}</div>
);
export const ErrorState = ({ message, onRetry }: { message: string; onRetry: () => void }) => (
  <div role="alert" className="state">
    <p>{message}</p>
    <button type="button" className="btn" onClick={onRetry}>Try again</button>
  </div>
);
