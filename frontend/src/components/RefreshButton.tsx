import { RefreshIcon } from './Icons';

export function RefreshButton({
  isFetching,
  isPending = false,
  onClick,
  label = 'Refresh',
}: {
  isFetching: boolean;
  isPending?: boolean;
  onClick: () => void;
  label?: string;
}) {
  const updating = isFetching && !isPending;
  return (
    <span className="refresh-control">
      {updating && (
        <span className="refresh-updating" role="status" aria-live="polite">
          Updating…
        </span>
      )}
      <button
        type="button"
        className="btn sec refresh-btn"
        onClick={onClick}
        disabled={isFetching}
        aria-label={label}
      >
        <RefreshIcon size={15} className={isFetching ? 'sp-spin' : undefined} />
        <span>Refresh</span>
      </button>
    </span>
  );
}

