import { DatePipe, NgTemplateOutlet } from '@angular/common';
import { Component, DestroyRef, OnInit, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ActivatedRoute, ParamMap, Router, RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { saveBlob } from '../../core/utils/download';
import { apiErrorMessage } from '../../core/utils/http';
import { DateInputComponent } from '../../shared/date-input/date-input.component';
import { ListPaginatorComponent } from '../../shared/pagination/list-paginator.component';
import { PaginatedListState } from '../../shared/pagination/paginated-list.state';
import { JobDetailsComponent } from './job-details.component';
import { JOB_STATUSES, JobFilters, JobListItem, JobOptions, JobStatus, statusTone } from './models/job.models';
import { JobsService } from './services/jobs.service';

const NO_FILTERS: JobFilters = {
  search: '',
  status: '',
  source: '',
  searched_by: '',
  posted_from: '',
  posted_to: '',
};

/** Job applications as a table. The filters and the page live in the URL, so refresh and Back keep the view. */
@Component({
  selector: 'app-jobs-list',
  standalone: true,
  imports: [
    DateInputComponent,
    DatePipe,
    JobDetailsComponent,
    ListPaginatorComponent,
    NgTemplateOutlet,
    ReactiveFormsModule,
    RouterLink,
  ],
  template: `
    <div class="space-y-3">
      <div class="flex flex-wrap items-center justify-end gap-2">
        <button type="button" class="btn-secondary text-xs" [disabled]="exporting() || !list.total" (click)="exportAll()">
          {{ exporting() ? 'Exporting…' : filtered ? 'Export filtered' : 'Export all' }}
        </button>
        <a routerLink="/jobs/new" queryParamsHandling="preserve" class="btn-primary text-xs no-underline">+ Add job</a>
      </div>

      <form class="flex flex-wrap items-center gap-2 text-sm" [formGroup]="filters" (ngSubmit)="applyFilters()">
        <input
          class="input-field !w-48"
          formControlName="search"
          maxlength="200"
          placeholder="Search…"
          aria-label="Search company, role or requirement"
        />
        <select class="input-field !w-auto" formControlName="status" aria-label="Status">
          <option value="">All statuses</option>
          @for (s of statuses; track s.value) {
            <option [value]="s.value">{{ s.label }}</option>
          }
        </select>
        <select class="input-field !w-auto" formControlName="source" aria-label="Source">
          <option value="">All sources</option>
          @for (name of options().sources; track name) {
            <option [value]="name">{{ name }}</option>
          }
        </select>
        <select class="input-field !w-auto" formControlName="searched_by" aria-label="Searched by">
          <option value="">Searched by anyone</option>
          @for (name of options().searched_by; track name) {
            <option [value]="name">{{ name }}</option>
          }
        </select>
        <app-date-input class="w-40" formControlName="posted_from" ariaLabel="Posted from" placeholder="Posted from" />
        <app-date-input class="w-40" formControlName="posted_to" ariaLabel="Posted to" placeholder="Posted to" />
        <button type="submit" class="btn-primary text-xs">Filter</button>
        @if (filtered) {
          <button type="button" class="btn-ghost text-xs" (click)="clearFilters()">Clear</button>
        }
      </form>

      @if (error()) {
        <p class="text-xs" style="color: var(--danger)" role="alert">{{ error() }}</p>
      }

      <div class="panel !p-0 overflow-hidden">
        @if (list.loading && !jobs.length) {
          <p class="p-4 text-sm" style="color: var(--text-muted)">Loading…</p>
        } @else if (!jobs.length) {
          <div class="empty-state">
            <p class="empty-state__title">{{ filtered ? 'No jobs match these filters' : 'No jobs yet' }}</p>
            <p class="empty-state__desc">
              {{ filtered ? 'Change or clear the filters.' : 'Add a job yourself, or let a connected bot add it.' }}
            </p>
          </div>
        } @else {
          <div class="space-y-2 p-3 md:hidden">
            @for (job of jobs; track job.id) {
              <article class="space-y-2 rounded border border-[var(--xp-border)] p-3 text-sm">
                <p class="font-medium">{{ job.role }}</p>
                <p>{{ job.company }}</p>
                <p class="text-xs" style="color: var(--text-muted)">
                  {{ job.source }} · {{ job.searched_by }} ·
                  {{ job.posted_date ? (job.posted_date | date: 'mediumDate') : 'No posting date' }}
                  @if (job.match_score !== null) {
                    · Match {{ job.match_score }}/100
                  }
                </p>
                @if (job.requirement_preview) {
                  <p class="line-clamp-2 text-xs">{{ job.requirement_preview }}</p>
                }
                <ng-container [ngTemplateOutlet]="noteCell" [ngTemplateOutletContext]="{ $implicit: job }" />
                <div class="flex flex-wrap items-center gap-2">
                  <select
                    class="input-field status-select !w-auto text-xs"
                    [class]="'badge--' + tone(job.status)"
                    [value]="job.status"
                    [attr.aria-label]="'Status of ' + job.role + ' at ' + job.company"
                    (change)="setStatus(job, $event)"
                  >
                    @for (s of statuses; track s.value) {
                      <option [value]="s.value" [selected]="s.value === job.status">{{ s.label }}</option>
                    }
                  </select>
                  @if (job.job_url) {
                    <a class="link text-xs" [href]="job.job_url" target="_blank" rel="noopener noreferrer">Open ↗</a>
                  }
                  <button type="button" class="btn-secondary text-xs" (click)="opened.set(job)">View</button>
                </div>
              </article>
            }
          </div>
          <div class="hidden overflow-x-auto md:block">
            <table class="w-full text-sm" style="min-width: 1320px">
              <thead class="border-b border-[var(--xp-border)] bg-[var(--xp-silver)] text-left">
                <tr>
                  <th class="px-3 py-2">Company</th>
                  <th class="px-3 py-2">Role</th>
                  <th class="px-3 py-2">Requirement</th>
                  <th class="px-3 py-2">Match</th>
                  <th class="px-3 py-2">Source</th>
                  <th class="px-3 py-2">Searched by</th>
                  <th class="px-3 py-2">Posted</th>
                  <th class="px-3 py-2">Status</th>
                  <th class="px-3 py-2">My note</th>
                  <th class="px-3 py-2">Job link</th>
                  <th class="px-3 py-2">Details</th>
                </tr>
              </thead>
              <tbody>
                @for (job of jobs; track job.id) {
                  <tr class="border-b border-[var(--xp-border)]" data-testid="job-row">
                    <td class="px-3 py-2 font-medium">{{ job.company }}</td>
                    <td class="px-3 py-2">{{ job.role }}</td>
                    <td class="max-w-xs px-3 py-2 text-xs" style="color: var(--text-muted)">
                      <span class="line-clamp-2">{{ job.requirement_preview || '—' }}</span>
                    </td>
                    <td class="whitespace-nowrap px-3 py-2" data-testid="job-match">
                      {{ job.match_score === null ? '—' : job.match_score + '/100' }}
                    </td>
                    <td class="px-3 py-2">{{ job.source }}</td>
                    <td class="px-3 py-2">{{ job.searched_by }}</td>
                    <td class="whitespace-nowrap px-3 py-2">
                      {{ job.posted_date ? (job.posted_date | date: 'mediumDate') : '—' }}
                    </td>
                    <td class="px-3 py-2">
                      <select
                        class="input-field status-select !w-auto text-xs"
                        [class]="'badge--' + tone(job.status)"
                        [value]="job.status"
                        [attr.aria-label]="'Status of ' + job.role + ' at ' + job.company"
                        (change)="setStatus(job, $event)"
                      >
                        @for (s of statuses; track s.value) {
                          <option [value]="s.value" [selected]="s.value === job.status">{{ s.label }}</option>
                        }
                      </select>
                    </td>
                    <td class="w-64 px-3 py-2 align-top">
                      <ng-container [ngTemplateOutlet]="noteCell" [ngTemplateOutletContext]="{ $implicit: job }" />
                    </td>
                    <td class="whitespace-nowrap px-3 py-2">
                      @if (job.job_url) {
                        <a class="link" [href]="job.job_url" target="_blank" rel="noopener noreferrer">Open ↗</a>
                      } @else {
                        —
                      }
                    </td>
                    <td class="px-3 py-2">
                      <button type="button" class="btn-secondary text-xs" (click)="opened.set(job)">View</button>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
          <app-list-paginator
            [total]="list.total"
            [pageSize]="list.pageSize"
            [currentPage]="list.currentPage"
            (pageChange)="showPage($event)"
          />
        }
      </div>
    </div>

    <ng-template #noteCell let-job>
      @if (noteJob()?.id === job.id) {
        <div class="space-y-1">
          <textarea
            class="input-field text-xs"
            rows="3"
            maxlength="8000"
            [value]="draft()"
            [attr.aria-label]="'Note for ' + job.role + ' at ' + job.company"
            (input)="draft.set($any($event.target).value)"
          ></textarea>
          <div class="flex gap-2">
            <button type="button" class="btn-primary text-xs" [disabled]="savingNote()" (click)="saveNote(job)">Save</button>
            <button type="button" class="btn-ghost text-xs" [disabled]="savingNote()" (click)="noteJob.set(null)">
              Cancel
            </button>
          </div>
        </div>
      } @else {
        @if (job.notes) {
          <p class="line-clamp-3 whitespace-pre-line text-xs">{{ job.notes }}</p>
        }
        <button type="button" class="link text-xs" (click)="editNote(job)">{{ job.notes ? 'Edit note' : 'Add note' }}</button>
      }
    </ng-template>

    @if (opened(); as job) {
      <app-job-details
        [jobId]="job.id"
        [title]="job.role + ' · ' + job.company"
        (closed)="opened.set(null)"
        (deleted)="onDeleted()"
      />
    }
  `,
})
export class JobsListComponent implements OnInit {
  private readonly jobsService = inject(JobsService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);
  private request?: Subscription;
  private applied: JobFilters = NO_FILTERS;

  readonly statuses = JOB_STATUSES;
  readonly tone = statusTone;
  readonly list = new PaginatedListState();
  readonly options = signal<JobOptions>({ sources: [], searched_by: [] });
  readonly opened = signal<JobListItem | null>(null);
  readonly exporting = signal(false);
  readonly noteJob = signal<JobListItem | null>(null);
  readonly draft = signal('');
  readonly savingNote = signal(false);
  readonly error = signal('');
  readonly filters = inject(FormBuilder).nonNullable.group(NO_FILTERS);
  jobs: JobListItem[] = [];

  ngOnInit(): void {
    this.jobsService.options().subscribe({ next: (options) => this.options.set(options) });
    this.route.queryParamMap
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((params) => this.readUrl(params));
    this.destroyRef.onDestroy(() => this.request?.unsubscribe());
  }

  get filtered(): boolean {
    return Object.values(this.applied).some(Boolean);
  }

  applyFilters(): void {
    const values = this.filters.getRawValue();
    const unchanged = JSON.stringify(values) === JSON.stringify(this.applied) && this.list.currentPage === 1;
    // The same URL does not navigate, so reload to show jobs that bots added meanwhile.
    if (unchanged) this.load();
    else this.navigate(values, 1);
  }

  clearFilters(): void {
    this.navigate(NO_FILTERS, 1);
  }

  showPage(page: number): void {
    this.navigate(this.applied, page);
  }

  setStatus(job: JobListItem, event: Event): void {
    const select = event.target as HTMLSelectElement;
    const status = select.value as JobStatus;
    this.error.set('');
    this.jobsService.update(job.id, { status }).subscribe({
      next: () => (job.status = status),
      error: (err) => {
        select.value = job.status;
        this.error.set(apiErrorMessage(err, 'Could not change the status.'));
      },
    });
  }

  editNote(job: JobListItem): void {
    this.draft.set(job.notes ?? '');
    this.noteJob.set(job);
  }

  saveNote(job: JobListItem): void {
    const notes = this.draft().trim() || null;
    this.savingNote.set(true);
    this.error.set('');
    this.jobsService.update(job.id, { notes }).subscribe({
      next: () => {
        job.notes = notes;
        this.noteJob.set(null);
        this.savingNote.set(false);
      },
      error: (err) => {
        this.error.set(apiErrorMessage(err, 'Could not save the note.'));
        this.savingNote.set(false);
      },
    });
  }

  exportAll(): void {
    this.exporting.set(true);
    this.error.set('');
    this.jobsService.exportAll(this.applied).subscribe({
      next: (blob) => {
        saveBlob(blob, 'lifeos-jobs.csv');
        this.exporting.set(false);
      },
      error: () => {
        this.error.set('Export failed. Please try again.');
        this.exporting.set(false);
      },
    });
  }

  onDeleted(): void {
    this.opened.set(null);
    this.load();
  }

  private readUrl(params: ParamMap): void {
    const names = Object.keys(NO_FILTERS) as (keyof JobFilters)[];
    this.applied = Object.fromEntries(names.map((name) => [name, params.get(name) ?? ''])) as unknown as JobFilters;
    this.filters.setValue(this.applied);
    this.list.setPage(Math.max(1, Math.floor(Number(params.get('page'))) || 1));
    this.load();
  }

  private navigate(filters: JobFilters, page: number): void {
    const queryParams = Object.fromEntries(Object.entries(filters).map(([name, value]) => [name, value || null]));
    void this.router.navigate([], {
      relativeTo: this.route,
      queryParams: { ...queryParams, page: page > 1 ? page : null },
    });
  }

  private load(): void {
    // A slower earlier answer must not replace a newer one.
    this.request?.unsubscribe();
    this.list.loading = true;
    this.error.set('');
    this.request = this.jobsService.list(this.applied, this.list.pageSize, this.list.offset).subscribe({
      next: ({ items, total }) => {
        this.jobs = items;
        this.list.total = total;
        this.list.loading = false;
        const lastPage = Math.max(1, Math.ceil(total / this.list.pageSize));
        if (this.list.currentPage > lastPage) this.showPage(lastPage);
      },
      error: (err) => {
        this.jobs = [];
        this.list.total = 0;
        this.list.loading = false;
        this.error.set(apiErrorMessage(err, 'Could not load jobs.'));
      },
    });
  }
}
