import { Component, OnInit, inject, signal } from '@angular/core';
import { AbstractControl, FormBuilder, ReactiveFormsModule, ValidationErrors, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { apiErrorMessage } from '../../core/utils/http';
import { DateInputComponent } from '../../shared/date-input/date-input.component';
import { TypeSelectComponent } from '../../shared/type-select/type-select.component';
import { JOB_STATUSES, JOB_TEXT_MAX, JobInput, JobOptions, JobStatus } from './models/job.models';
import { JobsService } from './services/jobs.service';

const NAME = [Validators.required, Validators.pattern(/\S/), Validators.maxLength(200)];
const LABEL = [Validators.required, Validators.maxLength(64)];
const TEXT = Validators.maxLength(JOB_TEXT_MAX);

function httpLink(control: AbstractControl<string>): ValidationErrors | null {
  const value = control.value.trim();
  return !value || /^https?:\/\//i.test(value) ? null : { link: true };
}

@Component({
  selector: 'app-job-form',
  standalone: true,
  imports: [DateInputComponent, ReactiveFormsModule, RouterLink, TypeSelectComponent],
  template: `
    <div class="max-w-3xl">
      <div class="panel !p-0 overflow-hidden">
        <div class="title-bar rounded-none border-x-0 border-t-0">{{ jobId ? 'Edit job' : 'Add job' }}</div>
        <form class="space-y-3 p-4 text-sm" [formGroup]="form" (ngSubmit)="submit()">
          <div class="grid gap-3 sm:grid-cols-2">
            <div>
              <label class="form-label" for="job-company">Company</label>
              <input id="job-company" class="input-field" formControlName="company" maxlength="200" />
            </div>
            <div>
              <label class="form-label" for="job-role">Role</label>
              <input id="job-role" class="input-field" formControlName="role" maxlength="200" />
            </div>
            <div>
              <span class="form-label">Source</span>
              <app-type-select formControlName="source" placeholder="Select or add a source…" [options]="options().sources" />
            </div>
            <div>
              <span class="form-label">Searched by</span>
              <app-type-select
                formControlName="searched_by"
                placeholder="Select or add a name…"
                [options]="options().searched_by"
              />
            </div>
            <div>
              <label class="form-label" for="job-posted">Job posting date</label>
              <app-date-input inputId="job-posted" formControlName="posted_date" />
            </div>
            <div>
              <label class="form-label" for="job-status">Status</label>
              <select id="job-status" class="input-field" formControlName="status">
                @for (s of statuses; track s.value) {
                  <option [value]="s.value">{{ s.label }}</option>
                }
              </select>
            </div>
            <div>
              <label class="form-label" for="job-match">Match score (0 to 100)</label>
              <input id="job-match" class="input-field" type="number" min="0" max="100" formControlName="match_score" />
              @if (form.controls.match_score.invalid) {
                <p class="text-xs" style="color: var(--danger)">Enter a whole number from 0 to 100</p>
              }
            </div>
          </div>
          @for (field of fields; track field.name) {
            <div>
              <label class="form-label" [attr.for]="'job-' + field.name">{{ field.label }}</label>
              @if (field.link) {
                <input
                  class="input-field"
                  [id]="'job-' + field.name"
                  [formControlName]="field.name"
                  maxlength="2048"
                  placeholder="https://…"
                />
                @if (form.controls[field.name].hasError('link')) {
                  <p class="text-xs" style="color: var(--danger)">Start the link with http:// or https://</p>
                }
              } @else {
                <textarea
                  class="input-field"
                  [rows]="field.rows"
                  [id]="'job-' + field.name"
                  [formControlName]="field.name"
                  [attr.maxlength]="textMax"
                ></textarea>
              }
            </div>
          }
          <p class="text-xs" style="color: var(--text-muted)">
            Resume and cover letter text can use Markdown. LifeOS can turn it into a PDF under View, where you can also upload your own.
          </p>
          @if (error()) {
            <p class="text-xs" style="color: var(--danger)" role="alert">{{ error() }}</p>
          }
          <div class="flex gap-2">
            <button type="submit" class="btn-primary" [disabled]="form.invalid || saving() || !ready()">
              {{ saving() ? 'Saving…' : 'Save' }}
            </button>
            <a routerLink="/jobs" queryParamsHandling="preserve" class="btn-secondary no-underline">Cancel</a>
          </div>
        </form>
      </div>
    </div>
  `,
})
export class JobFormComponent implements OnInit {
  private readonly jobs = inject(JobsService);
  private readonly router = inject(Router);

  readonly jobId = inject(ActivatedRoute).snapshot.paramMap.get('id');
  readonly statuses = JOB_STATUSES;
  readonly textMax = JOB_TEXT_MAX;
  readonly options = signal<JobOptions>({ sources: [], searched_by: [] });
  readonly saving = signal(false);
  /** False until the job being edited has loaded. */
  readonly ready = signal(!this.jobId);
  readonly error = signal('');

  readonly fields = [
    { name: 'job_url', label: 'Job link', link: true, rows: 1 },
    { name: 'requirement', label: 'Requirement', link: false, rows: 5 },
    { name: 'bot_note', label: 'Bot note', link: false, rows: 3 },
    { name: 'notes', label: 'My notes', link: false, rows: 3 },
    { name: 'resume_text', label: 'Resume for this job', link: false, rows: 14 },
    { name: 'resume_url', label: 'Resume link', link: true, rows: 1 },
    { name: 'cover_letter_text', label: 'Cover letter for this job', link: false, rows: 10 },
    { name: 'cover_letter_url', label: 'Cover letter link', link: true, rows: 1 },
  ] as const;

  readonly form = inject(FormBuilder).nonNullable.group({
    company: ['', NAME],
    role: ['', NAME],
    source: ['LinkedIn', LABEL],
    searched_by: ['manual', LABEL],
    posted_date: [''],
    status: ['saved' as JobStatus],
    match_score: [null as number | null, [Validators.min(0), Validators.max(100), Validators.pattern(/^\d+$/)]],
    job_url: ['', httpLink],
    requirement: ['', TEXT],
    bot_note: ['', TEXT],
    notes: ['', TEXT],
    resume_text: ['', TEXT],
    resume_url: ['', httpLink],
    cover_letter_text: ['', TEXT],
    cover_letter_url: ['', httpLink],
  });

  ngOnInit(): void {
    this.jobs.options().subscribe({ next: (options) => this.options.set(options) });
    if (!this.jobId) return;
    this.jobs.get(this.jobId).subscribe({
      next: (job) => {
        const names = Object.keys(this.form.controls) as (keyof typeof this.form.controls)[];
        this.form.patchValue(Object.fromEntries(names.map((name) => [name, job[name] ?? ''])));
        this.ready.set(true);
      },
      error: (err) => this.error.set(apiErrorMessage(err, 'Could not load this job.')),
    });
  }

  submit(): void {
    if (this.form.invalid || this.saving() || !this.ready()) return;
    const data = this.changedFields();
    this.saving.set(true);
    this.error.set('');
    const request = this.jobId ? this.jobs.update(this.jobId, data) : this.jobs.create(data);
    request.subscribe({
      next: () => void this.router.navigate(['/jobs'], { queryParamsHandling: 'preserve' }),
      error: (err) => {
        this.error.set(apiErrorMessage(err, 'Could not save this job.'));
        this.saving.set(false);
      },
    });
  }

  /** An edit sends only what the user touched, so it cannot undo what a bot changed meanwhile. */
  private changedFields(): JobInput {
    const entries = Object.entries(this.form.controls)
      .filter(([, control]) => !this.jobId || control.dirty)
      .map(([name, { value }]) => [name, typeof value === 'string' ? value.trim() || null : value]);
    return Object.fromEntries(entries) as JobInput;
  }
}
