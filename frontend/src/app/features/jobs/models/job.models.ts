export type JobStatus = 'saved' | 'applied' | 'interview' | 'offer' | 'rejected' | 'on_hold' | 'not_interested' | 'not_available';

export type JobStatusTone = 'default' | 'primary' | 'success' | 'danger' | 'warning' | 'info';

/** The tone is the colour of the status in the app's badge styles. */
export const JOB_STATUSES: { value: JobStatus; label: string; tone: JobStatusTone }[] = [
  { value: 'saved', label: 'Saved', tone: 'default' },
  { value: 'applied', label: 'Applied', tone: 'success' },
  { value: 'interview', label: 'Interview', tone: 'info' },
  { value: 'offer', label: 'Offer', tone: 'primary' },
  { value: 'rejected', label: 'Rejected', tone: 'danger' },
  { value: 'on_hold', label: 'On hold', tone: 'warning' },
  { value: 'not_interested', label: 'Not interested', tone: 'default' },
  { value: 'not_available', label: 'Not available', tone: 'default' },
];

export function statusTone(status: JobStatus): JobStatusTone {
  return JOB_STATUSES.find((s) => s.value === status)?.tone ?? 'default';
}

/** Longest text a bot can read back in full. */
export const JOB_TEXT_MAX = 8000;

interface JobBase {
  id: string;
  company: string;
  role: string;
  job_url: string | null;
  source: string;
  searched_by: string;
  posted_date: string | null;
  status: JobStatus;
  /** How well the user matches the job, 0 to 100. */
  match_score: number | null;
  created_at: string;
  updated_at: string;
}

export interface JobListItem extends JobBase {
  requirement_preview: string | null;
  /** The user's own note. */
  notes: string | null;
}

export type JobDocument = 'resume' | 'cover_letter';

/** A finished PDF that a bot sent for one job. */
export interface JobFile {
  id: string;
  filename: string;
  size_bytes: number;
  created_at: string;
}

export interface Job extends JobBase {
  requirement: string | null;
  bot_note: string | null;
  notes: string | null;
  resume_text: string | null;
  resume_url: string | null;
  cover_letter_text: string | null;
  cover_letter_url: string | null;
  resume_file: JobFile | null;
  cover_letter_file: JobFile | null;
}

export type JobInput = Partial<Omit<Job, 'id' | 'created_at' | 'updated_at' | 'resume_file' | 'cover_letter_file'>>;

export interface JobOptions {
  sources: string[];
  searched_by: string[];
}

/** Field names match both the API and the page URL. Empty means not filtered. */
export interface JobFilters {
  search: string;
  status: string;
  source: string;
  searched_by: string;
  posted_from: string;
  posted_to: string;
}
