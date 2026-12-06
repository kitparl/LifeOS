import { localIsoDate } from '../../core/utils/date';
import { EventListItem } from './models/calendar.models';

export interface CalendarRoutineDay {
  date: Date;
  blocks: EventListItem[];
}

export function isRoutineEvent(id: string, sourceModule?: string | null): boolean {
  return sourceModule === 'routine' || id.startsWith('routine:');
}

export function routineIdFromEvent(id: string): string | undefined {
  return id.startsWith('routine:') ? id.split(':')[1] : undefined;
}

/** Count every routine occurrence on each local calendar day it overlaps. */
export function groupRoutineDays(events: EventListItem[], start: Date, end: Date): Map<string, CalendarRoutineDay> {
  const days = new Map<string, CalendarRoutineDay>();
  for (const event of events) {
    if (!isRoutineEvent(event.id, event.source_module)) continue;

    const startsAt = new Date(event.starts_at);
    const endsAt = event.ends_at ? new Date(event.ends_at) : new Date(startsAt.getTime() + 1);
    const first = new Date(Math.max(startsAt.getTime(), start.getTime()));
    const last = Math.min(endsAt.getTime(), end.getTime());
    if (first.getTime() >= last) continue;

    let date = new Date(first.getFullYear(), first.getMonth(), first.getDate());
    while (date.getTime() < last) {
      const key = localIsoDate(date);
      const day = days.get(key);
      if (day) day.blocks.push(event);
      else days.set(key, { date, blocks: [event] });
      date = new Date(date.getFullYear(), date.getMonth(), date.getDate() + 1);
    }
  }
  return days;
}

const blockTime = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });

export function routineBlockTime(event: EventListItem, date: Date): string {
  const day = localIsoDate(date);
  const start = new Date(event.starts_at);
  if (!event.ends_at) return blockTime.format(start);
  const end = new Date(event.ends_at);
  const endLabel = blockTime.format(end) + (localIsoDate(end) > day ? ' next day' : '');
  return localIsoDate(start) < day ? `Continuing until ${endLabel}` : `${blockTime.format(start)} – ${endLabel}`;
}
