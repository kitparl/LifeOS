import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router, convertToParamMap, provideRouter } from '@angular/router';
import { environment } from '../../../environments/environment';
import { JobFormComponent } from './job-form.component';

const API = `${environment.apiUrl}/jobs`;

describe('JobFormComponent', () => {
  let http: HttpTestingController;

  function create(id?: string): ComponentFixture<JobFormComponent> {
    TestBed.configureTestingModule({
      imports: [JobFormComponent],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: ActivatedRoute, useValue: { snapshot: { paramMap: convertToParamMap(id ? { id } : {}) } } },
      ],
    });
    http = TestBed.inject(HttpTestingController);
    spyOn(TestBed.inject(Router), 'navigate').and.resolveTo(true);
    const fixture = TestBed.createComponent(JobFormComponent);
    fixture.detectChanges();
    http.expectOne(`${API}/options`).flush({ sources: [], searched_by: [] });
    return fixture;
  }

  afterEach(() => http.verify());

  it('creates a job with empty fields as null', () => {
    const form = create().componentInstance;
    form.submit();
    http.expectNone(API);

    form.form.patchValue({ company: ' Acme ', role: 'Dev' });
    form.submit();
    const { body } = http.expectOne(API).request;
    expect(body).toEqual(
      jasmine.objectContaining({ company: 'Acme', role: 'Dev', searched_by: 'manual', status: 'saved', job_url: null }),
    );
  });

  it('accepts whole scores from 0 to 100', () => {
    const { match_score: score } = create().componentInstance.form.controls;
    for (const value of [null, 0, 100]) {
      score.setValue(value);
      expect(score.valid).withContext(String(value)).toBeTrue();
    }
    for (const value of [-1, 101, 82.5]) {
      score.setValue(value);
      expect(score.valid).withContext(String(value)).toBeFalse();
    }
  });

  it('refuses links that are not http or https', () => {
    const form = create().componentInstance;
    form.form.patchValue({ company: 'Acme', role: 'Dev', job_url: 'javascript:alert(1)' });
    expect(form.form.invalid).toBeTrue();
    form.form.patchValue({ job_url: 'https://acme.example' });
    expect(form.form.valid).toBeTrue();
  });

  it('sends only the fields the user changed', () => {
    const fixture = create('j1');
    http.expectOne(`${API}/j1`).flush({ company: 'Acme', role: 'Dev', source: 'Naukri', searched_by: 'dot', status: 'saved' });
    fixture.detectChanges();
    const notes: HTMLTextAreaElement = fixture.nativeElement.querySelector('#job-notes');
    notes.value = 'Call back';
    notes.dispatchEvent(new Event('input'));
    fixture.componentInstance.submit();
    expect(http.expectOne(`${API}/j1`).request.body).toEqual({ notes: 'Call back' });
  });
});
