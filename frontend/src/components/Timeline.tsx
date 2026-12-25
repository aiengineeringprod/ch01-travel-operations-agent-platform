import type { TimelineEvent } from '../api/types';
import { formatDateTime } from '../data/format';
import { StateBadge } from './StateBadge';

export function Timeline({ events }: { events: TimelineEvent[] }) {
  if (events.length === 0) return <p className="muted">No events yet.</p>;
  return (
    <ol className="timeline">
      {events.map((ev, i) => (
        <li key={`${ev.at}-${i}`} className="timeline-item">
          <time dateTime={ev.at} className="small muted">{formatDateTime(ev.at)}</time>
          <div>
            <strong>{ev.kind}</strong> <span className="muted small">by {ev.actor_id}</span>
            <p className="small">{ev.message}</p>
            {ev.state && <StateBadge state={ev.state} />}
          </div>
        </li>
      ))}
    </ol>
  );
}
