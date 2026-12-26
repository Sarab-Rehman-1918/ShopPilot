import { apiMode, type ApiMode } from '../lib/mode';

export function ModeBadge({ mode = apiMode() }: { mode?: ApiMode }) {
  return (
    <span className="mode-group">
      <span className={`mode ${mode.kind}`}>
        <span className="mode-dot" aria-hidden="true" />
        {mode.label}{mode.warning ? `. ${mode.warning}` : ''}
      </span>
      {mode.notice && <span className="mode test">{mode.notice}</span>}
    </span>
  );
}
