import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ActivatedRoute, ParamMap, Router, convertToParamMap, provideRouter } from '@angular/router';
import { BehaviorSubject } from 'rxjs';
import { environment } from '../../../environments/environment';
import { JobsListComponent } from './jobs-list.component';
import { JobListItem } from './models/job.models';

const API = `${environment.apiUrl}/jobs`;

function job(overrides: Partial<JobListItem> = {}): JobListItem {
  return {
    id: 'j1',
    company: 'Acme',
    role: 'Backend Dev',
    requirement_preview: 'Python',
    notes: null,
    job_url: 'https://acme.example/1',
    source: 'LinkedIn',
    searched_by: 'dot',
    posted_date: '2026-12-18',
    status: 'saved',
    match_score: 82,
    created_at: '2026-12-18T00:00:00Z',
    updated_at: '2026-12-18T00:00:00Z',
    ...overrides,
  };
}

describe('JobsListComponent', () => {
  let fixture: ComponentFixture<JobsListComponent>;
  let http: HttpTestingController;
  let navigate: jasmine.Spy;
  let params: BehaviorSubject<ParamMap>;

  beforeEach(() => {
    params = new BehaviorSubject(convertToParamMap({}));
    TestBed.configureTestingModule({
      imports: [JobsListComponent],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: ActivatedRoute, useValue: { queryParamMap: params, snapshot: {} } },
      ],
    });
    fixture = TestBed.createComponent(JobsListComponent);
    http = TestBed.inject(HttpTestingController);
    navigate = spyOn(TestBed.inject(Router), 'navigate').and.resolveTo(true);
  });

  afterEach(() => http.verify());

  function listRequest(): TestRequest {
    return http.expectOne((r) => r.url === API);
  }

  function start(rows: JobListItem[], total = rows.length): TestRequest {
    fixture.detectChanges();
    http.expectOne(`${API}/options`).flush({ sources: ['LinkedIn'], searched_by: ['dot'] });
    const request = listRequest();
    request.flush(rows, { headers: { 'X-Total-Count': String(total) } });
    fixture.detectChanges();
    return request;
  }

  function row(): HTMLElement {
    return fixture.nativeElement.querySelector('[data-testid="job-row"]');
  }

  it('shows each job with its link in a new tab', () => {
    start([job()]);
    const link = row().querySelector('a')!;
    expect(link.getAttribute('href')).toBe('https://acme.example/1');
    expect(link.target).toBe('_blank');
    expect(link.rel).toContain('noopener');
    expect(row().textContent).toContain('Acme');
    expect(row().textContent).toContain('82/100');
  });

  it('identifies creation as the sort date even when the posting date is unknown', () => {
    const latest = job({ posted_date: null });
    start([latest], 32);
    expect(fixture.nativeElement.querySelector('th[aria-sort="descending"]').textContent).toContain('Created');
    expect(fixture.nativeElement.querySelector('[aria-live="polite"]').textContent).toContain('32 jobs');
    expect(row().querySelector('time')!.dateTime).toBe(latest.created_at);
    expect(row().querySelector('time')!.textContent).toMatch(/\d{1,2}:\d{2} (AM|PM)/);
    expect(row().textContent).toContain('No posting date');
  });

  it('shows a score of zero, and a dash when there is none', () => {
    start([job({ match_score: 0 }), job({ id: 'j2', match_score: null })]);
    const cells = fixture.nativeElement.querySelectorAll('[data-testid="job-match"]') as NodeListOf<HTMLElement>;
    expect(Array.from(cells, (cell) => cell.textContent!.trim())).toEqual(['0/100', '—']);
  });

  it('reads the filters and page from the URL', () => {
    params.next(convertToParamMap({ status: 'applied', posted_from: '2026-12-01', page: '2' }));
    const { params: sent } = start([job()], 30).request;
    expect(sent.get('status')).toBe('applied');
    expect(sent.get('posted_from')).toBe('2026-12-01');
    expect(sent.get('offset')).toBe('25');
    expect(sent.has('source')).toBeFalse();
    expect(fixture.componentInstance.filters.value.status).toBe('applied');
  });

  it('goes back to the first page when a filter changes', () => {
    params.next(convertToParamMap({ page: '2' }));
    start([job()], 30);
    fixture.componentInstance.filters.patchValue({ source: 'LinkedIn' });
    fixture.componentInstance.applyFilters();
    const { queryParams } = navigate.calls.mostRecent().args[1];
    expect(queryParams.source).toBe('LinkedIn');
    expect(queryParams.page).toBeNull();
  });

  it('reloads when the same filter is applied again', () => {
    start([job()]);
    fixture.componentInstance.applyFilters();
    expect(navigate).not.toHaveBeenCalled();
    listRequest().flush([]);
  });

  it('moves to the last page when the current one no longer exists', () => {
    params.next(convertToParamMap({ page: '9' }));
    start([], 30);
    expect(navigate.calls.mostRecent().args[1].queryParams.page).toBe(2);
  });

  it('saves a new status, and restores the old one when saving fails', () => {
    start([job()]);
    const select = row().querySelector('select')!;
    expect(select.value).toBe('saved');

    select.value = 'applied';
    select.dispatchEvent(new Event('change'));
    const saved = http.expectOne(`${API}/j1`);
    expect(saved.request.body).toEqual({ status: 'applied' });
    saved.flush({});
    expect(fixture.componentInstance.jobs[0].status).toBe('applied');

    select.value = 'offer';
    select.dispatchEvent(new Event('change'));
    http.expectOne(`${API}/j1`).flush({ detail: 'Nope' }, { status: 500, statusText: 'Error' });
    fixture.detectChanges();
    expect(select.value).toBe('applied');
    expect(fixture.nativeElement.querySelector('[role="alert"]').textContent).toContain('Nope');
  });

  it('adds and edits the note of a job, and keeps the editor open when saving fails', () => {
    start([job()]);
    const click = (label: string) =>
      [...fixture.nativeElement.querySelectorAll('button')]
        .find((b: HTMLButtonElement) => b.textContent?.trim() === label)
        .click();
    click('Add note');
    fixture.detectChanges();
    const box = fixture.nativeElement.querySelector('textarea') as HTMLTextAreaElement;
    box.value = ' Call on Monday ';
    box.dispatchEvent(new Event('input'));

    click('Save');
    http.expectOne(`${API}/j1`).flush({ detail: 'Nope' }, { status: 500, statusText: 'Error' });
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('textarea')).not.toBeNull();

    click('Save');
    const saved = http.expectOne(`${API}/j1`);
    expect(saved.request.body).toEqual({ notes: 'Call on Monday' });
    saved.flush({});
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('textarea')).toBeNull();
    expect(row().textContent).toContain('Call on Monday');
    expect(row().textContent).toContain('Edit note');
  });

  it('lists the not interested status', () => {
    start([job({ status: 'not_interested' })]);
    expect(row().querySelector('select')!.value).toBe('not_interested');
  });

  it('colours the status, and follows a change', () => {
    start([job({ status: 'applied' })]);
    const select = row().querySelector('select')!;
    expect(select.classList).toContain('badge--success');
    select.value = 'rejected';
    select.dispatchEvent(new Event('change'));
    http.expectOne(`${API}/j1`).flush({});
    fixture.detectChanges();
    expect(select.classList).toContain('badge--danger');
    expect(select.classList).not.toContain('badge--success');
  });

  it('opens the resume and cover letter of one job', () => {
    start([job()]);
    Array.from(row().querySelectorAll('button')).find((b) => b.textContent!.trim() === 'View')!.click();
    fixture.detectChanges();
    http.expectOne(`${API}/j1`).flush({
      ...job(),
      requirement: 'Python, 4 years',
      bot_note: 'Strong match',
      notes: null,
      resume_text: '# My resume',
      resume_url: null,
      cover_letter_text: 'Dear team',
      cover_letter_url: null,
    });
    fixture.detectChanges();
    http.expectOne((r) => r.url === `${environment.apiUrl}/files`).flush([]);

    const popup: HTMLElement = fixture.nativeElement.querySelector('app-job-details');
    expect(popup.textContent).toContain('Strong match');
    expect(popup.querySelector('[data-testid="job-document"]')!.textContent).toContain('My resume');
    Array.from(popup.querySelectorAll('button')).find((b) => b.textContent!.includes('Cover letter'))!.click();
    fixture.detectChanges();
    expect(popup.querySelector('[data-testid="job-document"]')!.textContent).toContain('Dear team');
  });
});
