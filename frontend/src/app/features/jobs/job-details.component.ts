import { DatePipe } from '@angular/common';
import { Component, EventEmitter, Input, OnInit, Output, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { copyText } from '../../core/utils/clipboard';
import { saveBlob } from '../../core/utils/download';
import { apiErrorMessage, blobErrorMessage } from '../../core/utils/http';
import { ConfirmService } from '../../shared/confirm/confirm.service';
import { downloadMarkdown, sanitizeMarkdownFilename } from '../../shared/markdown/markdown-export';
import { MarkdownPipe } from '../../shared/markdown/markdown.pipe';
import { ModalComponent } from '../../shared/modal/modal.component';
import { TabHubComponent, TabHubItem } from '../../shared/tab-hub/tab-hub.component';
import { DocumentViewerService } from '../../shared/document-viewer/document-viewer.service';
import { AttachmentListComponent } from '../files/components/attachment-list.component';
import { FilesService } from '../files/services/files.service';
import { JOB_STATUSES, Job, JobDocument, JobFile, statusTone } from './models/job.models';
import { JobsService } from './services/jobs.service';

/** Popup with everything about one job, including the resume and cover letter written for it. */
@Component({
  selector: 'app-job-details',
  standalone: true,
  imports: [AttachmentListComponent, DatePipe, MarkdownPipe, ModalComponent, RouterLink, TabHubComponent],
  template: `
    <app-modal [open]="true" [title]="title" maxWidth="820px" [maximizable]="true" (closed)="closed.emit()">
      <div body class="space-y-4 text-sm">
        @if (error()) {
          <p class="text-xs" style="color: var(--danger)" role="alert">{{ error() }}</p>
        }
        @if (job(); as j) {
          <dl class="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <div>
              <dt class="text-xs" style="color: var(--text-muted)">Status</dt>
              <dd>
                <span class="badge" [class]="'badge--' + tone(j.status)">{{ statusLabel(j) }}</span>
              </dd>
            </div>
            <div>
              <dt class="text-xs" style="color: var(--text-muted)">Match</dt>
              <dd>{{ j.match_score === null ? '—' : j.match_score + '/100' }}</dd>
            </div>
            <div>
              <dt class="text-xs" style="color: var(--text-muted)">Source</dt>
              <dd>{{ j.source }}</dd>
            </div>
            <div>
              <dt class="text-xs" style="color: var(--text-muted)">Searched by</dt>
              <dd>{{ j.searched_by }}</dd>
            </div>
            <div>
              <dt class="text-xs" style="color: var(--text-muted)">Posted</dt>
              <dd>{{ j.posted_date ? (j.posted_date | date: 'mediumDate') : '—' }}</dd>
            </div>
            <div>
              <dt class="text-xs" style="color: var(--text-muted)">Updated</dt>
              <dd>{{ j.updated_at | date: 'mediumDate' }}</dd>
            </div>
            <div>
              <dt class="text-xs" style="color: var(--text-muted)">Job link</dt>
              <dd>
                @if (j.job_url) {
                  <a class="link" [href]="j.job_url" target="_blank" rel="noopener noreferrer">Open ↗</a>
                } @else {
                  —
                }
              </dd>
            </div>
          </dl>

          @for (section of sections(j); track section.label) {
            <section>
              <h3 class="text-xs font-semibold" style="color: var(--text-muted)">{{ section.label }}</h3>
              <p class="whitespace-pre-wrap break-words">{{ section.text }}</p>
            </section>
          }

          <section class="space-y-3">
            <app-tab-hub [tabs]="tabs" [activeId]="tab()" (tabChange)="selectTab($event)" />
            <div class="flex flex-wrap items-center gap-2">
              @if (documentUrl(j); as url) {
                <a class="link text-xs" [href]="url" target="_blank" rel="noopener noreferrer">Open link ↗</a>
              }
              @if (documentFile(j); as file) {
                <button type="button" class="btn-secondary text-xs" (click)="preview(file)">Preview PDF</button>
                <button type="button" class="btn-secondary text-xs" (click)="files.saveAsDownload(file)">
                  Download PDF
                </button>
              }
              @if (documentText(j); as text) {
                <button type="button" class="btn-secondary text-xs" [disabled]="making()" (click)="makePdf(j)">
                  {{ making() ? 'Making PDF…' : documentFile(j) ? 'PDF from text' : 'Download PDF' }}
                </button>
                <button type="button" class="btn-ghost text-xs" (click)="copy(text)">
                  {{ copied() ? 'Copied' : 'Copy' }}
                </button>
                <button type="button" class="btn-ghost text-xs" (click)="download(j, text)">Download text</button>
              }
            </div>
            @if (documentText(j); as text) {
              <div
                class="markdown-body break-words rounded border border-[var(--xp-border)] p-3"
                data-testid="job-document"
                [innerHTML]="text | markdown"
              ></div>
            } @else if (!documentUrl(j) && !documentFile(j)) {
              <p style="color: var(--text-muted)">Nothing saved yet. Use Edit to add text or a link.</p>
            }
          </section>

          <app-attachment-list
            module="jobs"
            [entityId]="j.id"
            title="Uploaded files"
            emptyText="No files yet."
            [enablePreview]="true"
            (removed)="load()"
          />
        } @else if (!error()) {
          <p style="color: var(--text-muted)">Loading…</p>
        }
      </div>
      <div footer class="flex flex-wrap justify-end gap-2">
        @if (job(); as j) {
          <button type="button" class="btn-ghost text-xs" style="color: var(--danger)" (click)="remove(j)">
            Delete
          </button>
          <button type="button" class="btn-secondary text-xs" (click)="exportJob(j)">Export</button>
          <a
            class="btn-primary text-xs no-underline"
            [routerLink]="['/jobs', j.id, 'edit']"
            queryParamsHandling="preserve"
            >Edit</a
          >
        }
      </div>
    </app-modal>
  `,
})
export class JobDetailsComponent implements OnInit {
  private readonly jobs = inject(JobsService);
  private readonly confirm = inject(ConfirmService);
  private readonly viewer = inject(DocumentViewerService);
  readonly files = inject(FilesService);

  @Input({ required: true }) jobId!: string;
  @Input() title = 'Job';
  @Output() readonly closed = new EventEmitter<void>();
  @Output() readonly deleted = new EventEmitter<void>();

  readonly tabs: TabHubItem[] = [
    { id: 'resume', label: 'Resume' },
    { id: 'cover_letter', label: 'Cover letter' },
  ];
  readonly job = signal<Job | null>(null);
  readonly tab = signal<JobDocument>('resume');
  readonly copied = signal(false);
  readonly making = signal(false);
  readonly error = signal('');

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.jobs.get(this.jobId).subscribe({
      next: (job) => this.job.set(job),
      error: (err) => this.error.set(apiErrorMessage(err, 'Could not load this job.')),
    });
  }

  readonly tone = statusTone;

  statusLabel(job: Job): string {
    return JOB_STATUSES.find((s) => s.value === job.status)?.label ?? job.status;
  }

  sections(job: Job): { label: string; text: string }[] {
    return [
      { label: 'Requirement', text: job.requirement ?? '' },
      { label: 'Bot note', text: job.bot_note ?? '' },
      { label: 'My notes', text: job.notes ?? '' },
    ].filter((section) => section.text);
  }

  documentText(job: Job): string | null {
    return this.tab() === 'resume' ? job.resume_text : job.cover_letter_text;
  }

  documentUrl(job: Job): string | null {
    return this.tab() === 'resume' ? job.resume_url : job.cover_letter_url;
  }

  documentFile(job: Job): JobFile | null {
    return this.tab() === 'resume' ? job.resume_file : job.cover_letter_file;
  }

  preview(file: JobFile): void {
    this.viewer.open({ documentId: file.id, fileName: file.filename, mimeType: 'application/pdf' });
  }

  makePdf(job: Job): void {
    const document = this.tab();
    this.making.set(true);
    this.error.set('');
    this.jobs.documentPdf(job.id, document).subscribe({
      next: (blob) => {
        const name = sanitizeMarkdownFilename(`${job.company} ${job.role} ${document.replace('_', ' ')}`, 'job');
        saveBlob(blob, name.replace(/\.md$/i, '.pdf'));
        this.making.set(false);
      },
      error: async (err) => {
        this.making.set(false);
        this.error.set(await blobErrorMessage(err, 'Could not make the PDF.'));
      },
    });
  }

  selectTab(id: string): void {
    this.tab.set(id as JobDocument);
    this.copied.set(false);
  }

  async copy(text: string): Promise<void> {
    this.copied.set(await copyText(text));
  }

  download(job: Job, text: string): void {
    const kind = this.tab() === 'resume' ? 'resume' : 'cover letter';
    downloadMarkdown(text, `${job.company} ${job.role} ${kind}`);
  }

  exportJob(job: Job): void {
    this.error.set('');
    this.jobs.exportOne(job.id).subscribe({
      next: (blob) => saveBlob(blob, sanitizeMarkdownFilename(`${job.company} ${job.role}`, 'job')),
      error: () => this.error.set('Export failed. Please try again.'),
    });
  }

  async remove(job: Job): Promise<void> {
    const ok = await this.confirm.confirm(
      `Delete “${job.role}” at ${job.company}? Its resume, cover letter and uploaded files are deleted too.`,
      'Delete job',
    );
    if (!ok) return;
    this.jobs.delete(job.id).subscribe({
      next: () => this.deleted.emit(),
      error: (err) => this.error.set(apiErrorMessage(err, 'Could not delete this job.')),
    });
  }
}
