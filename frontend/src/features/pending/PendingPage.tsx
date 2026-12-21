import { t } from '../../strings/en';

export function PendingPage({ title, week }: { title: string; week: string }) {
  return (
    <section>
      <h1>{title}</h1>
      <p className="muted">{t.pending(week)}</p>
    </section>
  );
}
