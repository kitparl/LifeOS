import { StickyNote } from './sticky-note.models';
import {
  STICKY_NOTES_PURGE_AFTER_DAYS,
  daysUntilPurge,
  groupPinnedByMonth,
  normalizeTag,
  stickyNoteDisplayTitle,
  stickyNoteMonthLabel,
  stickyNoteYearOptions,
} from './sticky-note.models';

describe('sticky-note.models', () => {
  describe('stickyNoteDisplayTitle', () => {
    it('prefers the explicit title', () => {
      expect(stickyNoteDisplayTitle({ title: 'Groceries', content: 'eggs\nmilk' })).toBe('Groceries');
    });

    it('strips Markdown emphasis from the fallback title', () => {
      expect(stickyNoteDisplayTitle({ title: null, content: 'Use **indexes** on *FKs*\nmore' })).toBe('Use indexes on FKs');
    });

    it('falls back to the first non-blank content line', () => {
      expect(stickyNoteDisplayTitle({ title: null, content: '\n  \nBuy milk\nmore text' })).toBe('Buy milk');
    });

    it('falls back to "New note" when both title and content are blank', () => {
      expect(stickyNoteDisplayTitle({ title: null, content: '' })).toBe('New note');
    });
  });

  describe('stickyNoteMonthLabel', () => {
    it('formats a YYYY-MM key as a month/year label', () => {
      expect(stickyNoteMonthLabel('2026-01')).toBe('January 2026');
    });
  });

  describe('groupPinnedByMonth', () => {
    const note = (id: string, note_month: string, created_at: string, is_pinned = true) =>
      ({ id, note_month, created_at, is_pinned }) as StickyNote;

    it('keeps only pinned notes, newest month first and newest note first within a month', () => {
      const groups = groupPinnedByMonth([
        note('a', '2026-10', '2026-10-02T10:00:00Z'),
        note('b', '2026-11', '2026-11-01T10:00:00Z'),
        note('c', '2026-10', '2026-10-20T10:00:00Z'),
        note('d', '2026-11', '2026-11-05T10:00:00Z', false),
      ]);
      expect(groups.map((g) => g.month)).toEqual(['2026-11', '2026-10']);
      expect(groups[1].notes.map((n) => n.id)).toEqual(['c', 'a']);
      expect(groups[0].notes.map((n) => n.id)).toEqual(['b']);
    });
  });

  describe('stickyNoteYearOptions', () => {
    it('includes the last 10 years, the selected year, and years with notes', () => {
      const years = stickyNoteYearOptions([{ month: '2014-03' }], 2030, new Date(2026, 8, 1));
      expect(years[0]).toBe(2030);
      expect(years).toContain(2026);
      expect(years).toContain(2016);
      expect(years).toContain(2014);
    });
  });

  describe('normalizeTag', () => {
    it('strips a leading # and lowercases', () => {
      expect(normalizeTag('#Scrum')).toBe('scrum');
    });

    it('trims whitespace', () => {
      expect(normalizeTag('  meeting  ')).toBe('meeting');
    });

    it('strips invalid characters, keeping letters/digits/underscore/hyphen', () => {
      expect(normalizeTag('New Requirement!')).toBe('newrequirement');
    });

    it('returns an empty string for a blank or #-only tag', () => {
      expect(normalizeTag('   ')).toBe('');
      expect(normalizeTag('#')).toBe('');
    });
  });

  describe('daysUntilPurge', () => {
    it('returns the full retention window for a note deleted just now', () => {
      expect(daysUntilPurge(new Date().toISOString())).toBe(STICKY_NOTES_PURGE_AFTER_DAYS);
    });

    it('never goes negative once the retention window has passed', () => {
      const longAgo = new Date(Date.now() - (STICKY_NOTES_PURGE_AFTER_DAYS + 5) * 24 * 60 * 60 * 1000).toISOString();
      expect(daysUntilPurge(longAgo)).toBe(0);
    });
  });
});
