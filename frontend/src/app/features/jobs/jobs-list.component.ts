import { DatePipe } from '@angular/common';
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
    ReactiveFormsModule,
    RouterLink,
  ],
  template: `
    <div class="@container space-y-3">
      <div class="flex flex-wrap items-center gap-2">
        <p class="mr-auto text-sm" aria-live="polite">
          @if (jobs.length) {
            <strong>{{ list.total }} {{ list.total === 1 ? 'job' : 'jobs' }}</strong>
            <span class="text-xs text-[var(--text-muted)] @max-md:block">
              <span class="@max-md:hidden"> · </span>Newest first
            </span>
          }
        </p>
        <button type="button" class="btn-secondary text-xs" [disabled]="exporting() || !list.total" (click)="exportAll()">
          {{ exporting() ? 'Exporting…' : filtered ? 'Export filtered' : 'Export all' }}
        </button>
        <a routerLink="/jobs/new" queryParamsHandling="preserve" class="btn-primary text-xs no-underline">+ Add job</a>
      </div>

      <form
        class="panel grid grid-cols-2 items-center gap-2 !p-3 text-sm @2xl:grid-cols-4"
        [formGroup]="filters"
        (ngSubmit)="applyFilters()"
      >
        <input
          type="search"
          class="input-field col-span-2 min-w-0"
          formControlName="search"
          maxlength="200"
          placeholder="Search company, role or requirement…"
          aria-label="Search company, role or requirement"
        />
        <select class="input-field min-w-0" formControlName="status" aria-label="Status">
          <option value="">All statuses</option>
          @for (s of statuses; track s.value) {
            <option [value]="s.value">{{ s.label }}</option>
          }
        </select>
        <select class="input-field min-w-0" formControlName="source" aria-label="Source">
          <option value="">All sources</option>
          @for (name of options().sources; track name) {
            <option [value]="name">{{ name }}</option>
          }
        </select>
        <select class="input-field col-span-2 min-w-0 @2xl:col-span-1" formControlName="searched_by" aria-label="Searched by">
          <option value="">Searched by anyone</option>
          @for (name of options().searched_by; track name) {
            <option [value]="name">{{ name }}</option>
          }
        </select>
        <app-date-input formControlName="posted_from" ariaLabel="Posted from" placeholder="Posted from" />
        <app-date-input formControlName="posted_to" ariaLabel="Posted to" placeholder="Posted to" />
        <div class="col-span-2 flex flex-wrap items-center gap-2 @2xl:col-span-1">
          <button type="submit" class="btn-primary flex-1 text-xs">Filter</button>
          @if (filtered) {
            <button type="button" class="btn-ghost text-xs" (click)="clearFilters()">Clear</button>
          }
        </div>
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
          <table class="w-full table-fixed text-left text-sm @max-4xl:block" aria-label="Jobs">
            <thead class="bg-[var(--xp-silver)] text-xs @max-4xl:sr-only">
              <tr>
                <th>Role and company</th>
                <th class="w-20">Match</th>
                <th class="w-[14%]">Source</th>
                <th class="w-40" aria-sort="descending">Created <span aria-hidden="true">↓</span></th>
                <th class="w-40">Status</th>
                <th class="w-36">My note</th>
                <th class="w-24">Actions</th>
              </tr>
            </thead>
            <tbody class="@max-4xl:block">
              @for (job of jobs; track job.id) {
                <tr class="border-t border-[var(--border)] @max-4xl:first:border-0" data-testid="job-row">
                  <td>
                    <p class="font-semibold">{{ job.role }}</p>
                    <p>{{ job.company }}</p>
                    @if (job.requirement_preview) {
                      <p class="mt-1 line-clamp-2 text-xs text-[var(--text-muted)]">{{ job.requirement_preview }}</p>
                    }
                  </td>
                  <td class="text-xs tabular-nums @max-4xl:self-start @max-4xl:text-right">
                    <span class="block text-[var(--text-muted)] @4xl:hidden">Match</span>
                    <span class="font-semibold" data-testid="job-match">
                      {{ job.match_score === null ? '—' : job.match_score + '/100' }}
                    </span>
                  </td>
                  <td class="col-span-2 text-xs">
                    {{ job.source }}
                    <span class="text-[var(--text-muted)] @4xl:block">
                      <span class="@4xl:hidden"> · </span>Searched by {{ job.searched_by }}
                    </span>
                  </td>
                  <td class="col-span-2 text-xs">
                    <span class="@4xl:hidden">Created </span>
                    <time [attr.datetime]="job.created_at" [title]="job.created_at | date: 'medium'">
                      {{ job.created_at | date: 'MMM d, y, h:mm a' }}
                    </time>
                    <span class="text-[var(--text-muted)] @4xl:block">
                      <span class="@4xl:hidden"> · </span>
                      {{ job.posted_date ? 'Posted ' + (job.posted_date | date: 'mediumDate') : 'No posting date' }}
                    </span>
                  </td>
                  <td class="@max-4xl:order-last">
                    <select
                      class="input-field status-select !w-auto max-w-full text-xs"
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
                  <td class="col-span-2">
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
                        <div class="flex flex-wrap gap-2">
                          <button type="button" class="btn-primary text-xs" [disabled]="savingNote()" (click)="saveNote(job)">
                            Save
                          </button>
                          <button type="button" class="btn-ghost text-xs" [disabled]="savingNote()" (click)="noteJob.set(null)">
                            Cancel
                          </button>
                        </div>
                      </div>
                    } @else {
                      @if (job.notes) {
                        <p class="line-clamp-3 whitespace-pre-line text-xs">{{ job.notes }}</p>
                      }
                      <button type="button" class="link text-xs" (click)="editNote(job)">
                        {{ job.notes ? 'Edit note' : 'Add note' }}
                      </button>
                    }
                  </td>
                  <td class="@max-4xl:order-last @max-4xl:text-right">
                    <div class="flex flex-wrap items-center justify-end gap-2 @4xl:flex-col @4xl:items-start">
                      <button type="button" class="btn-secondary text-xs" (click)="opened.set(job)">View</button>
                      @if (job.job_url) {
                        <a class="link text-xs" [href]="job.job_url" target="_blank" rel="noopener noreferrer">Open ↗</a>
                      }
                    </div>
                  </td>
                </tr>
              }
            </tbody>
          </table>
          <app-list-paginator
            class="block overflow-x-auto"
            [total]="list.total"
            [pageSize]="list.pageSize"
            [currentPage]="list.currentPage"
            (pageChange)="showPage($event)"
          />
        }
      </div>
    </div>

    @if (opened(); as job) {
      <app-job-details
        [jobId]="job.id"
        [title]="job.role + ' · ' + job.company"
        (closed)="opened.set(null)"
        (deleted)="onDeleted()"
      />
    }
  `,
  styles: `
    th, td { padding: 0.625rem; }
    tbody tr { overflow-wrap: anywhere; }

    @container (width < 56rem) {
      tbody tr {
        display: grid;
        grid-template-columns: minmax(0, 1fr) auto;
        align-items: center;
        gap: 0.5rem;
        padding: 0.75rem;
      }
      td { padding: 0; }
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
