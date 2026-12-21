import { apiMode, type ApiMode } from '../lib/mode';

export function ModeBadge({ mode = apiMode() }: { mode?: ApiMode }) {
  return (
    <>
      <span className={`mode ${mode.kind}`}>{mode.label}{mode.warning ? `. ${mode.warning}` : ''}</span>
      {mode.notice && <span className="mode test">{mode.notice}</span>}
    </>
  );
}
