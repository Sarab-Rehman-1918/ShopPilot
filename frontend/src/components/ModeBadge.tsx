import { apiMode, type ApiMode } from '../lib/mode';

export function ModeBadge({ mode = apiMode() }: { mode?: ApiMode }) {
  if (mode.kind === 'live' && mode.notice && !mode.warning) {
    return (
      <span className="mode-group">
        <span
          className="mode test"
          title="Connected to the shared test server with demo data, not production."
        >
          <span className="mode-dot" aria-hidden="true" />
          {mode.notice}
        </span>
      </span>
    );
  }
  return (
    <span className="mode-group">
      <span className={`mode ${mode.kind}`}>
        <span className="mode-dot" aria-hidden="true" />
        {mode.label}{mode.warning ? `. ${mode.warning}` : ''}
      </span>
      {mode.notice && (
        <span
          className="mode test"
          title="Connected to the shared test server with demo data, not production."
        >
          {mode.notice}
        </span>
      )}
    </span>
  );
}
