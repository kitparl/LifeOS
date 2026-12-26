import { ComponentFixture, TestBed, fakeAsync, flushMicrotasks, tick } from '@angular/core/testing';
import { HttpErrorResponse, provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import {
  LucideChevronLeft,
  LucideCircle,
  LucideCircleCheck,
  LucideCircleDot,
  LucideDownload,
  LucideExternalLink,
  LucideGraduationCap,
  LucideNotebookPen,
  LucidePencil,
  LucidePlay,
  LucidePlus,
  LucideRotateCcw,
  LucideSend,
  LucideTrash2,
  provideLucideIcons,
} from '@lucide/angular';
import { SwUpdate } from '@angular/service-worker';
import { BehaviorSubject } from 'rxjs';
import { accountStorageKey } from '../../../core/services/preferences-sync';
import { environment } from '../../../../environments/environment';
import { AdminProblemDetail, PatternDetail, PatternSummary, ProblemDetail } from '../models/dsa.models';
import { DsaDraftStore } from '../services/dsa-draft.store';
import { DsaPollTimeoutError } from '../services/dsa.service';
import { problemChanges, serverMessage } from './admin-problem-editor.page';
import { DsaOverviewPageComponent } from './dsa-overview.page';
import { PatternProblemsPageComponent } from './pattern-problems.page';
import { ProblemDetailPageComponent, actionErrorMessage } from './problem-detail.page';

const api = `${environment.apiUrl}/dsa`;
const icons = provideLucideIcons(
  LucideChevronLeft,
  LucideCircle,
  LucideCircleCheck,
  LucideCircleDot,
  LucideDownload,
  LucideExternalLink,
  LucideGraduationCap,
  LucideNotebookPen,
  LucidePencil,
  LucidePlay,
  LucidePlus,
  LucideRotateCcw,
  LucideSend,
  LucideTrash2,
);

const summary = (slug: string, week: number, number: number): PatternSummary => ({
  slug,
  number,
  name: slug,
  description: 'd',
  week,
  total: 4,
  solved: 1,
  attempted: 2,
});

const TWO_SUM_LEETCODE_URL = 'https://leetcode.com/problems/two-sum/';

const PROBLEM: ProblemDetail = {
  slug: 'two-sum',
  title: 'Two Sum',
  difficulty: 'easy',
  tags: ['blind75'],
  is_variant: false,
  status: 'published',
  pattern_slug: 'two-pointers',
  pattern_name: 'Two Pointers',
  statement: 'Find two numbers.',
  constraints: '- small',
  signature: {
    kind: 'function',
    name: 'twoSum',
    params: [
      { name: 'nums', type: 'int[]' },
      { name: 'target', type: 'int' },
    ],
    returns: 'int[]',
  },
  time_limit_ms: 1000,
  memory_limit_mb: 256,
  samples: [{ input: [[2, 7], 9], expected: [0, 1], explanation: '2 + 7 = 9' }],
  starter_code: { python: 'class Solution: ...', cpp: '// cpp starter' },
  languages: ['python', 'cpp'],
  progress: 'not_started',
  solved_elsewhere: false,
  leetcode: { url: TWO_SUM_LEETCODE_URL, related: false },
};

function setup(params: Record<string, string> = {}, query$ = new BehaviorSubject(convertToParamMap({}))) {
  // The explainer language is cached here, and the next test must not start with it.
  localStorage.removeItem(accountStorageKey('lifeos-dsa-explainer-prefs', null));
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(),
      provideHttpClientTesting(),
      provideRouter([]),
      icons,
      // Not under a service worker, as in development: offline saving is unavailable.
      { provide: SwUpdate, useValue: { isEnabled: false } },
      {
        provide: ActivatedRoute,
        useValue: {
          snapshot: { paramMap: convertToParamMap(params) },
          paramMap: new BehaviorSubject(convertToParamMap(params)),
          queryParamMap: query$,
        },
      },
    ],
  });
  return TestBed.inject(HttpTestingController);
}

describe('DsaOverviewPageComponent', () => {
  it('groups patterns by phase in order', () => {
    const http = setup();
    const fixture = TestBed.createComponent(DsaOverviewPageComponent);
    fixture.detectChanges();
    http.expectOne(`${api}/patterns`).flush([summary('b', 2, 9), summary('a', 1, 1), summary('c', 1, 2)]);
    fixture.detectChanges();
    const headings = [...fixture.nativeElement.querySelectorAll('h2')].map((h: HTMLElement) => h.textContent?.trim());
    expect(headings).toEqual(['Phase 1', 'Phase 2']);
    expect(fixture.nativeElement.querySelector('[data-testid="dsa-overview-pattern-a"]')).toBeTruthy();
    expect(fixture.nativeElement.querySelector('[data-testid="dsa-overview-totals"]').textContent).toContain('3 solved');
    http.verify();
  });

  it('shows a retryable error', () => {
    const http = setup();
    const fixture = TestBed.createComponent(DsaOverviewPageComponent);
    fixture.detectChanges();
    http.expectOne(`${api}/patterns`).flush('boom', { status: 500, statusText: 'err' });
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain("couldn't load the patterns");
    (fixture.nativeElement.querySelector('[data-testid="dsa-state-retry-button"]') as HTMLButtonElement).click();
    http.expectOne(`${api}/patterns`).flush([]);
    expect(fixture.componentInstance.error()).toBeFalse();
    http.verify();
  });

  it('opens the lessons page and closes it from inside the page', async () => {
    const http = setup();
    const fixture = TestBed.createComponent(DsaOverviewPageComponent);
    fixture.detectChanges();
    http.expectOne(`${api}/patterns`).flush([summary('a', 1, 1)]);
    fixture.detectChanges();
    const el: HTMLElement = fixture.nativeElement;

    (el.querySelector('[data-testid="dsa-overview-lessons-button"]') as HTMLButtonElement).click();
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/preferences/dsa-explainer`).flush({ key: 'dsa-explainer', value: null, updated_at: null });
    const frame = el.querySelector('app-dsa-pattern-explainer iframe') as HTMLIFrameElement;
    expect(frame.getAttribute('src')).toMatch(/^\/dsa\/index\.html\?theme=(light|dark)&lang=en$/);

    const closed = new Promise((resolve) => el.querySelector('dialog')?.addEventListener('close', resolve));
    window.dispatchEvent(new MessageEvent('message', { data: 'dsa-explainer:close', source: frame.contentWindow }));
    await closed;
    fixture.detectChanges();
    expect(el.querySelector('app-dsa-pattern-explainer')).toBeNull();
    http.verify();
  });
});

describe('DsaOverviewPageComponent download menu', () => {
  it('offers the zip and explains why offline saving is unavailable', async () => {
    const http = setup();
    const fixture = TestBed.createComponent(DsaOverviewPageComponent);
    fixture.detectChanges();
    http.expectOne(`${api}/patterns`).flush([]);
    const el: HTMLElement = fixture.nativeElement;
    const button = el.querySelector('[data-testid="dsa-overview-download-button"]') as HTMLButtonElement;
    expect(button.getAttribute('aria-expanded')).toBe('false');

    button.click();
    await fixture.whenStable();
    fixture.detectChanges();
    expect(button.getAttribute('aria-expanded')).toBe('true');
    const zip = el.querySelector('[data-testid="dsa-overview-download-zip"]') as HTMLAnchorElement;
    expect(zip.getAttribute('href')).toBe('/dsa-lessons.zip');
    expect(zip.hasAttribute('download')).toBeTrue();
    const save = el.querySelector('[data-testid="dsa-overview-save-offline"]') as HTMLButtonElement;
    expect(save.disabled).toBeTrue();
    expect(save.textContent).toContain('Reload LifeOS once, then try again');

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    fixture.detectChanges();
    expect(el.querySelector('[data-testid="dsa-overview-download-zip"]')).toBeNull();
    http.verify();
  });
});

describe('PatternProblemsPageComponent', () => {
  const explainerPrefs = `${environment.apiUrl}/preferences/dsa-explainer`;
  const detail: PatternDetail = {
    ...summary('two-pointers', 1, 1),
    problems: [
      { slug: 'easy-one', title: 'Easy One', difficulty: 'easy', tags: [], is_variant: false, status: 'published', progress: 'solved', solved_elsewhere: false, leetcode: PROBLEM.leetcode },
      {
        slug: 'hard-draft', title: 'Hard Draft', difficulty: 'hard', tags: ['blind75'], is_variant: true,
        status: 'draft', progress: 'not_started', solved_elsewhere: false,
        leetcode: { url: 'https://leetcode.com/problems/linked-list-cycle-ii/', related: true },
      },
    ],
  };

  it('links only published problems and filters by query params', () => {
    const query$ = new BehaviorSubject(convertToParamMap({}));
    const http = setup({ slug: 'two-pointers' }, query$);
    const fixture: ComponentFixture<PatternProblemsPageComponent> = TestBed.createComponent(PatternProblemsPageComponent);
    fixture.detectChanges();
    http.expectOne(explainerPrefs).flush({ key: 'dsa-explainer', value: null, updated_at: null });
    http.expectOne(`${api}/patterns/two-pointers`).flush(detail);
    fixture.detectChanges();
    const el: HTMLElement = fixture.nativeElement;
    expect(el.querySelector('[data-testid="dsa-problem-link-easy-one"]')).toBeTruthy();
    expect(el.querySelector('[data-testid="dsa-problem-link-hard-draft"]')).toBeNull();
    expect(el.querySelector('[data-testid="dsa-problem-row-hard-draft"]')?.textContent).toContain('Coming soon');
    const links = el.querySelectorAll<HTMLAnchorElement>('[data-testid="dsa-leetcode-link"]');
    expect(Array.from(links, (link) => link.href)).toEqual([
      TWO_SUM_LEETCODE_URL,
      'https://leetcode.com/problems/linked-list-cycle-ii/',
    ]);
    expect(Array.from(links, (link) => link.target)).toEqual(['_blank', '_blank']);
    expect(links[1].textContent).toContain('Related');

    query$.next(convertToParamMap({ difficulty: 'hard' }));
    fixture.detectChanges();
    expect(el.querySelector('[data-testid="dsa-problem-row-easy-one"]')).toBeNull();
    expect(el.querySelector('[data-testid="dsa-problem-row-hard-draft"]')).toBeTruthy();
    http.verify();
  });

  it('ticks "done elsewhere" next to the LeetCode link and reloads the counts', () => {
    const http = setup({ slug: 'two-pointers' });
    const fixture = TestBed.createComponent(PatternProblemsPageComponent);
    fixture.detectChanges();
    http.expectOne(explainerPrefs).flush({ key: 'dsa-explainer', value: null, updated_at: null });
    http.expectOne(`${api}/patterns/two-pointers`).flush(detail);
    fixture.detectChanges();
    const row = fixture.nativeElement.querySelector('[data-testid="dsa-problem-row-hard-draft"]') as HTMLElement;
    const box = row.querySelector('[data-testid="dsa-done-elsewhere"]') as HTMLInputElement;
    expect(box.checked).toBeFalse();

    box.click();
    const put = http.expectOne(`${api}/problems/hard-draft/solved-elsewhere`);
    expect(put.request.method).toBe('PUT');
    expect(put.request.body).toEqual({ done: true });
    put.flush({ progress: 'solved', solved_elsewhere: true });
    http.expectOne(`${api}/patterns/two-pointers`).flush({ ...detail, solved: 2 });
    expect(fixture.componentInstance.pattern()?.solved).toBe(2);
    http.verify();
  });

  it('opens the lesson page of the pattern and closes it from the button and from inside the page', async () => {
    const http = setup({ slug: 'two-pointers' });
    const fixture: ComponentFixture<PatternProblemsPageComponent> = TestBed.createComponent(PatternProblemsPageComponent);
    fixture.detectChanges();
    http.expectOne(explainerPrefs).flush({ key: 'dsa-explainer', value: null, updated_at: null });
    http.expectOne(`${api}/patterns/two-pointers`).flush(detail);
    fixture.detectChanges();
    const el: HTMLElement = fixture.nativeElement;
    const open = () => {
      (el.querySelector('[data-testid="dsa-pattern-explain-button"]') as HTMLButtonElement).click();
      fixture.detectChanges();
      return el.querySelector('app-dsa-pattern-explainer iframe') as HTMLIFrameElement;
    };
    const explainer = () => el.querySelector('app-dsa-pattern-explainer');
    /** The browser reports a closed dialog asynchronously. */
    const closedBy = async (action: () => void) => {
      const done = new Promise((resolve) => el.querySelector('dialog')?.addEventListener('close', resolve));
      action();
      await done;
      fixture.detectChanges();
    };
    const pressEscapeIn = (source: Window | null) =>
      window.dispatchEvent(new MessageEvent('message', { data: 'dsa-explainer:close', source }));

    expect(open().getAttribute('src')).toMatch(/^\/dsa\/pattern\/01-two-pointers\/index\.html\?theme=(light|dark)&lang=en$/);
    expect(el.querySelector('dialog')?.open).toBeTrue();
    await closedBy(() => (el.querySelector('[data-testid="dsa-explainer-close"]') as HTMLButtonElement).click());
    expect(explainer()).toBeNull();

    const frame = open();
    const src = frame.getAttribute('src');
    window.dispatchEvent(new MessageEvent('message', { data: 'dsa-explainer:lang:hi', source: frame.contentWindow }));
    const put = http.expectOne(explainerPrefs);
    expect(put.request.method).toBe('PUT');
    expect(put.request.body).toEqual({ value: { language: 'hi' } });
    fixture.detectChanges();
    expect(frame.getAttribute('src')).withContext('the open lesson is not restarted').toBe(src);
    pressEscapeIn(window);
    expect(el.querySelector('dialog')?.open).toBeTrue();
    await closedBy(() => pressEscapeIn(frame.contentWindow));
    expect(explainer()).toBeNull();
    expect(open().getAttribute('src')).withContext('the choice is remembered').toContain('lang=hi');
    http.verify();
  });

  it('opens and closes the pattern note', () => {
    const http = setup({ slug: 'two-pointers' });
    const fixture: ComponentFixture<PatternProblemsPageComponent> = TestBed.createComponent(PatternProblemsPageComponent);
    fixture.detectChanges();
    http.expectOne(explainerPrefs).flush({ key: 'dsa-explainer', value: null, updated_at: null });
    http.expectOne(`${api}/patterns/two-pointers`).flush(detail);
    fixture.detectChanges();
    const button = fixture.nativeElement.querySelector('[data-testid="dsa-pattern-note-button"]') as HTMLButtonElement;
    expect(button.getAttribute('aria-expanded')).toBe('false');

    button.click();
    fixture.detectChanges();
    http.expectOne(`${api}/patterns/two-pointers/note`).flush({ content: 'shrink from both ends', updated_at: null });
    fixture.detectChanges();
    expect(button.getAttribute('aria-expanded')).toBe('true');
    expect(fixture.nativeElement.querySelector('[data-testid="dsa-note-editor"]')).toBeTruthy();

    button.click();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[data-testid="dsa-note-editor"]')).toBeNull();
    http.verify();
  });
});

describe('ProblemDetailPageComponent', () => {
  let fixture: ComponentFixture<ProblemDetailPageComponent>;
  let http: HttpTestingController;
  const el = () => fixture.nativeElement as HTMLElement;
  const click = (id: string) => (el().querySelector(`[data-testid="${id}"]`) as HTMLButtonElement).click();

  let store: Map<string, string>;

  const create = (stored: Record<string, string> = {}) => {
    http = setup({ slug: 'two-sum' });
    const drafts = TestBed.inject(DsaDraftStore);
    store = new Map(Object.entries(stored));
    drafts.storage = () =>
      ({
        getItem: (k: string) => store.get(k) ?? null,
        setItem: (k: string, v: string) => void store.set(k, v),
        removeItem: (k: string) => void store.delete(k),
      }) as unknown as Storage;
    fixture = TestBed.createComponent(ProblemDetailPageComponent);
    fixture.detectChanges();
    http.expectOne(`${api}/me`).flush({ can_edit: false });
    http
      .expectOne(`${environment.apiUrl}/preferences/dsa-explainer`)
      .flush({ key: 'dsa-explainer', value: null, updated_at: null });
    http.expectOne(`${api}/problems/two-sum`).flush(PROBLEM);
    fixture.detectChanges();
  };

  it('renders the statement, examples and starter code for the first language', () => {
    create();
    expect(el().textContent).toContain('Two Sum');
    expect(el().querySelector('[data-testid="dsa-detail-example-0"]')?.textContent).toContain('2 + 7 = 9');
    expect(fixture.componentInstance.initialCode).toBe('class Solution: ...');
    expect(el().querySelector('[data-testid="dsa-detail-edit-link"]')).toBeNull();
    const leetcode = el().querySelector<HTMLAnchorElement>('[data-testid="dsa-leetcode-link"]');
    expect(leetcode?.href).toBe(TWO_SUM_LEETCODE_URL);
    expect(leetcode?.target).toBe('_blank');
    expect(leetcode?.rel).toBe('noopener noreferrer');
    http.verify();
  });

  it('opens the lesson page of a problem that has one', () => {
    http = setup({ slug: '3sum' });
    fixture = TestBed.createComponent(ProblemDetailPageComponent);
    fixture.detectChanges();
    http.expectOne(`${api}/me`).flush({ can_edit: true });
    http
      .expectOne(`${environment.apiUrl}/preferences/dsa-explainer`)
      .flush({ key: 'dsa-explainer', value: { language: 'hi' }, updated_at: null });
    http.expectOne(`${api}/problems/3sum`).flush({ ...PROBLEM, slug: '3sum', title: '3Sum' });
    fixture.detectChanges();
    expect(el().querySelector('[data-testid="dsa-detail-edit-link"]')).toBeTruthy();
    expect(el().querySelector('dialog')).toBeNull();
    click('dsa-problem-explain-button');
    fixture.detectChanges();
    const frame = el().querySelector('app-dsa-pattern-explainer iframe') as HTMLIFrameElement;
    expect(frame.getAttribute('src')).toMatch(/^\/dsa\/pattern\/01-two-pointers\/3sum\.html\?theme=(light|dark)&lang=hi$/);
    expect(frame.title).toBe('3Sum explained');
    http.verify();
  });

  it('offers no lesson for a problem without a page', () => {
    http = setup({ slug: 'my-own-problem' });
    fixture = TestBed.createComponent(ProblemDetailPageComponent);
    fixture.detectChanges();
    http.expectOne(`${api}/me`).flush({ can_edit: true });
    http.expectOne(`${api}/problems/my-own-problem`).flush({ ...PROBLEM, slug: 'my-own-problem' });
    fixture.detectChanges();
    expect(el().querySelector('[data-testid="dsa-detail-edit-link"]')).toBeTruthy();
    expect(el().querySelector('[data-testid="dsa-problem-explain-button"]')).toBeNull();
    http.verify();
  });

  it('marks the problem done elsewhere, and unticks the box if saving fails', () => {
    create();
    const box = () => el().querySelector('[data-testid="dsa-done-elsewhere"]') as HTMLInputElement;
    box().click();
    http.expectOne(`${api}/problems/two-sum/solved-elsewhere`).flush({ progress: 'solved', solved_elsewhere: true });
    fixture.detectChanges();
    expect(fixture.componentInstance.problem()?.progress).toBe('solved');
    expect(box().checked).toBeTrue();

    box().click();
    http.expectOne(`${api}/problems/two-sum/solved-elsewhere`).flush('boom', { status: 500, statusText: 'err' });
    fixture.detectChanges();
    expect(box().checked).toBeTrue();
    expect(fixture.componentInstance.problem()?.solved_elsewhere).toBeTrue();
    http.verify();
  });

  it('shows the problem note in its own tab', () => {
    create();
    click('dsa-detail-tab-note');
    fixture.detectChanges();
    http.expectOne(`${api}/problems/two-sum/note`).flush({ content: '', updated_at: null });
    fixture.detectChanges();
    expect(el().querySelector('[data-testid="dsa-note-editor"]')).toBeTruthy();
    expect(el().querySelector('[data-testid="dsa-note-status"]')?.textContent).toContain('Saved automatically');
    http.verify();
  });

  it('starts with the examples as test cases, one field per parameter', () => {
    create();
    expect(fixture.componentInstance.cases()).toEqual([['[2,7]', '9']]);
    const nums = el().querySelector('[data-testid="dsa-case-field-nums"]') as HTMLTextAreaElement;
    expect(nums).toBeTruthy();
    expect(el().querySelector('[data-testid="dsa-test-cases"]')?.textContent).toContain('int[]');
    http.verify();
  });

  it('adds a copy of the current case and saves the cases', () => {
    create();
    click('dsa-case-add-button');
    fixture.detectChanges();
    expect(fixture.componentInstance.cases()).toEqual([['[2,7]', '9'], ['[2,7]', '9']]);
    expect(fixture.componentInstance.selectedCase()).toBe(1);
    expect(JSON.parse(store.get('dsa:cases:two-sum') ?? 'null')).toEqual([['[2,7]', '9'], ['[2,7]', '9']]);
    http.verify();
  });

  it('restores saved cases that fit the signature, and resets to the examples', () => {
    create({ 'dsa:cases:two-sum': JSON.stringify([['[1,2]', '3']]) });
    expect(fixture.componentInstance.cases()).toEqual([['[1,2]', '3']]);
    click('dsa-case-reset-button');
    fixture.detectChanges();
    expect(fixture.componentInstance.cases()).toEqual([['[2,7]', '9']]);
    expect(store.has('dsa:cases:two-sum')).toBeFalse();
    http.verify();
  });

  it('ignores saved cases that no longer fit the signature', () => {
    create({ 'dsa:cases:two-sum': JSON.stringify([['[1,2]']]) });
    expect(fixture.componentInstance.cases()).toEqual([['[2,7]', '9']]);
    http.verify();
  });

  it('runs every test case and shows the results', fakeAsync(() => {
    create();
    fixture.componentInstance.setCases([['[2,7]', '9'], ['[1,2]', '3']]);
    fixture.detectChanges();
    click('dsa-detail-run-button');
    const post = http.expectOne(`${api}/problems/two-sum/run`);
    expect(post.request.body).toEqual({ language: 'python', code: 'class Solution: ...', inputs: [[[2, 7], 9], [[1, 2], 3]] });
    post.flush({ id: 'r1', status: 'pending' });
    http.expectOne(`${api}/runs/r1`).flush({
      id: 'r1',
      status: 'done',
      verdict: 'Accepted',
      message: null,
      failed_case: null,
      cases: [{ index: 0, input: [[2, 7], 9], expected: [0, 1], actual: [0, 1], passed: true, ms: 1.5, error: null, is_custom: false, unchecked_reason: null }],
      stdout: 'hello',
      stderr: '',
    });
    fixture.detectChanges();
    expect(fixture.componentInstance.consoleTab()).toBe('result');
    expect(el().querySelector('[data-testid="dsa-run-results"]')?.textContent).toContain('hello');
    expect(el().querySelector('[data-testid="dsa-run-summary"]')?.textContent).toContain('1/1 cases passed');
    expect(el().querySelector('[data-testid="dsa-run-case-0"]')?.textContent).toContain('target =');
    expect(fixture.componentInstance.busy()).toBeNull();
    tick(1000);
    http.verify();
  }));

  it('does not call a run of only custom cases Accepted, and names the case the program stopped on', fakeAsync(() => {
    create();
    fixture.componentInstance.setCases([['[1,2]', '3'], ['[4,5]', '9']]);
    click('dsa-detail-run-button');
    http.expectOne(`${api}/problems/two-sum/run`).flush({ id: 'r1', status: 'pending' });
    const custom = {
      input: [[1, 2], 3], expected: null, actual: [0, 1], passed: null, ms: 1, error: null, is_custom: true, unchecked_reason: null,
    };
    http.expectOne(`${api}/runs/r1`).flush({
      id: 'r1', status: 'done', verdict: 'Accepted', message: null, failed_case: null,
      cases: [{ index: 0, ...custom }, { index: 1, ...custom }], stdout: '', stderr: '',
    });
    fixture.detectChanges();
    const results = () => el().querySelector('[data-testid="dsa-run-results"]')?.textContent ?? '';
    expect(results()).toContain('Finished');
    expect(results()).not.toContain('Accepted');

    click('dsa-detail-run-button');
    http.expectOne(`${api}/problems/two-sum/run`).flush({ id: 'r2', status: 'pending' });
    http.expectOne(`${api}/runs/r2`).flush({
      id: 'r2', status: 'done', verdict: 'Time Limit Exceeded', message: 'Time Limit Exceeded', failed_case: 2,
      cases: [{ index: 0, ...custom }], stdout: '', stderr: '',
    });
    fixture.detectChanges();
    expect(el().querySelector('[data-testid="dsa-run-stopped-case"]')?.textContent).toContain('stopped on case 2');
    tick(1000);
    http.verify();
  }));

  it('shows a custom case checked by the reference as passed or failed, and why one was not checked', fakeAsync(() => {
    create();
    fixture.componentInstance.setCases([['[1,2]', '3'], ['[4,5]', '9']]);
    click('dsa-detail-run-button');
    http.expectOne(`${api}/problems/two-sum/run`).flush({ id: 'r1', status: 'pending' });
    const noReference = "No reference solution for this problem, so this case isn't checked.";
    http.expectOne(`${api}/runs/r1`).flush({
      id: 'r1', status: 'done', verdict: 'Wrong Answer', message: null, failed_case: 1, stdout: '', stderr: '',
      cases: [
        { index: 0, input: [[1, 2], 3], expected: [0, 1], actual: [1, 0], passed: false, ms: 1, error: null, is_custom: true, unchecked_reason: null },
        { index: 1, input: [[4, 5], 9], expected: null, actual: [0, 1], passed: null, ms: 1, error: null, is_custom: true, unchecked_reason: noReference },
      ],
    });
    fixture.detectChanges();
    const case0 = el().querySelector('[data-testid="dsa-run-case-0"]')!;
    expect(case0.textContent).toContain('Failed');
    expect(case0.textContent).toContain('Expected');
    expect(case0.querySelector('[title="Expected output from our reference solution"]')).toBeTruthy();
    click('dsa-run-tab-1');
    fixture.detectChanges();
    expect(el().querySelector('[data-testid="dsa-run-case-unchecked-1"]')?.textContent).toContain('No reference solution');
    expect(el().querySelector('[data-testid="dsa-run-summary"]')?.textContent).toContain('0/1 cases passed');
    tick(1000);
    http.verify();
  }));

  it('shows run results as case tabs, opening the first failed case', fakeAsync(() => {
    create();
    fixture.componentInstance.setCases([['[2,7]', '9'], ['[1,2]', '3']]);
    click('dsa-detail-run-button');
    http.expectOne(`${api}/problems/two-sum/run`).flush({ id: 'r1', status: 'pending' });
    const base = { ms: 1, error: null, is_custom: false, unchecked_reason: null };
    http.expectOne(`${api}/runs/r1`).flush({
      id: 'r1', status: 'done', verdict: 'Wrong Answer', message: null, failed_case: 2, stdout: '', stderr: '',
      cases: [
        { ...base, index: 0, input: [[2, 7], 9], expected: [0, 1], actual: [0, 1], passed: true },
        { ...base, index: 1, input: [[1, 2], 3], expected: [0, 1], actual: [1, 1], passed: false },
      ],
    });
    fixture.detectChanges();
    const q = (id: string) => el().querySelector(`[data-testid="${id}"]`);
    expect(q('dsa-run-tab-0')?.textContent).toContain('Case 1');
    expect(q('dsa-run-tab-1')?.textContent).toContain('Case 2');
    expect(q('dsa-run-tab-1')?.getAttribute('aria-pressed')).toBe('true');
    expect(q('dsa-run-case-0')).toBeNull();
    expect(q('dsa-run-case-1')?.textContent).toContain('Failed');

    click('dsa-run-tab-0');
    fixture.detectChanges();
    expect(q('dsa-run-case-1')).toBeNull();
    expect(q('dsa-run-case-0')?.textContent).toContain('Passed');
    tick(1000);
    http.verify();
  }));

  it('rejects a case too large to run without calling the API', () => {
    create();
    const big = JSON.stringify(Array.from({ length: 20_000 }, (_, i) => i));
    fixture.componentInstance.setCases([['[2,7]', '9'], [big, '3']]);
    fixture.componentInstance.run();
    fixture.detectChanges();
    expect(el().querySelector('[data-testid="dsa-detail-action-error"]')?.textContent).toContain('Case 2 is too large');
    expect(fixture.componentInstance.selectedCase()).toBe(1);
    http.verify();
  });

  describe('editor position', () => {
    const pane = (id: string) => el().querySelector(`[data-testid="${id}"]`) as HTMLElement;
    const order = (id: string) => Number(pane(id).style.order);
    const layout = () => pane('dsa-detail-layout').style;

    it('puts the editor on the right by default', fakeAsync(() => {
      create();
      flushMicrotasks(); // ngModel writes the select's value in a microtask
      expect((pane('dsa-detail-position-select') as HTMLSelectElement).value).toBe('right');
      expect(layout().getPropertyValue('--dsa-cols')).not.toBe('');
      expect(layout().getPropertyValue('--dsa-rows')).toBe('');
      expect(order('dsa-detail-description-pane')).toBeLessThan(order('dsa-detail-editor-pane'));
      http.verify();
    }));

    it('stacks the editor on top when chosen, and remembers it', () => {
      create();
      const select = pane('dsa-detail-position-select') as HTMLSelectElement;
      select.value = 'top';
      select.dispatchEvent(new Event('change'));
      fixture.detectChanges();
      expect(store.get('dsa:editor-position')).toBe('top');
      expect(layout().getPropertyValue('--dsa-rows')).not.toBe('');
      expect(layout().getPropertyValue('--dsa-cols')).toBe('');
      expect(order('dsa-detail-editor-pane')).toBeLessThan(order('dsa-detail-description-pane'));
      expect(pane('dsa-detail-divider').getAttribute('aria-orientation')).toBe('horizontal');
      http.verify();
    });

    it('restores a remembered position', fakeAsync(() => {
      create({ 'dsa:editor-position': 'left' });
      flushMicrotasks();
      expect((pane('dsa-detail-position-select') as HTMLSelectElement).value).toBe('left');
      expect(layout().getPropertyValue('--dsa-cols')).not.toBe('');
      expect(order('dsa-detail-editor-pane')).toBeLessThan(order('dsa-detail-description-pane'));
      http.verify();
    }));
  });

  it('rejects invalid JSON without calling the API and shows the bad case', () => {
    create();
    fixture.componentInstance.setCases([['[2,7]', '9'], ['[1,', '3']]);
    fixture.componentInstance.run();
    fixture.detectChanges();
    expect(el().querySelector('[data-testid="dsa-detail-action-error"]')?.textContent).toContain('Case 2: nums is not valid JSON');
    expect(fixture.componentInstance.selectedCase()).toBe(1);
    expect(fixture.componentInstance.consoleTab()).toBe('cases');
    http.verify();
  });

  it('shows the first failing test of a submission and can add it as a test case', fakeAsync(() => {
    create();
    click('dsa-detail-submit-button');
    http.expectOne(`${api}/problems/two-sum/submissions`).flush({ id: 's1', status: 'pending' });
    http.expectOne(`${api}/submissions/s1`).flush({
      id: 's1', language: 'python', status: 'done', verdict: 'Wrong Answer', passed: 3, total: 5, runtime_ms: null, memory_kb: 2048,
      created_at: '2026-09-26T10:00:00Z', problem_slug: 'two-sum', code: 'x', failed_case: 4, message: null,
      failed_test: { input: [[3, 3], 6], expected: [0, 1], actual: [1, 0], error: null, answered: true, is_sample: false },
    });
    fixture.detectChanges();
    const failed = el().querySelector('[data-testid="dsa-submission-failed-test"]')?.textContent ?? '';
    expect(failed).toContain('Failed on test 4');
    expect(failed).toContain('Hidden');
    expect(failed).toContain('nums =');
    expect(failed).toContain('[1,0]');
    click('dsa-submission-use-case-button');
    fixture.detectChanges();
    expect(fixture.componentInstance.cases()).toEqual([['[2,7]', '9'], ['[3,3]', '6']]);
    expect(fixture.componentInstance.selectedCase()).toBe(1);
    expect(fixture.componentInstance.consoleTab()).toBe('cases');
    tick(1000);
    http.verify();
  }));

  it('explains when the judge is not configured', fakeAsync(() => {
    create();
    click('dsa-detail-submit-button');
    http.expectOne(`${api}/problems/two-sum/submissions`).flush({ detail: 'The judge is not configured' }, { status: 503, statusText: 'x' });
    fixture.detectChanges();
    expect(el().querySelector('[data-testid="dsa-detail-action-error"]')?.textContent).toContain("isn't available");
    tick(1000);
    http.verify();
  }));

  it('marks the problem solved after an accepted submission', fakeAsync(() => {
    create();
    click('dsa-detail-submit-button');
    http.expectOne(`${api}/problems/two-sum/submissions`).flush({ id: 's1', status: 'pending' });
    http.expectOne(`${api}/submissions/s1`).flush({
      id: 's1', language: 'python', status: 'done', verdict: 'Accepted', passed: 5, total: 5, runtime_ms: 3, memory_kb: 2048,
      created_at: '2026-09-26T10:00:00Z', problem_slug: 'two-sum', code: 'x', failed_case: null, failed_test: null, message: null,
    });
    fixture.detectChanges();
    expect(fixture.componentInstance.problem()?.progress).toBe('solved');
    expect(el().querySelector('[data-testid="dsa-submission-result"]')?.textContent).toContain('5/5');
    tick(1000);
    http.verify();
  }));
});

describe('DSA page helpers', () => {
  it('maps action errors to friendly text', () => {
    expect(actionErrorMessage(new DsaPollTimeoutError())).toContain('too long');
    expect(actionErrorMessage(new HttpErrorResponse({ status: 429, error: { detail: 'Too many runs' } }))).toBe('Too many runs');
    expect(actionErrorMessage(new HttpErrorResponse({ status: 500, error: { detail: 'trace' } }))).toContain('Something went wrong');
  });

  it('builds a minimal admin update and rejects bad signature JSON', () => {
    const p = { ...PROBLEM, compare_mode: 'exact', checker: null, edited_in_ui: false, tests: [] } as AdminProblemDetail;
    const form = {
      title: 'Two Sum', difficulty: 'easy' as const, status: 'published' as const, is_variant: false, tags: 'blind75',
      statement: 'New.', constraints: '- small', signature: JSON.stringify(p.signature), compare_mode: 'exact' as const,
      checker: '', time_limit_ms: 1000, memory_limit_mb: 256,
    };
    expect(problemChanges(p, form)).toEqual({ statement: 'New.' });
    expect(() => problemChanges(p, { ...form, signature: '{' })).toThrow();
    expect(serverMessage(new HttpErrorResponse({ status: 400, error: { detail: 'Bad test' } }))).toBe('Bad test');
  });
});
