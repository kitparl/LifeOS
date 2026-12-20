import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { environment } from '../../../environments/environment';
import { DocumentViewerService } from '../../shared/document-viewer/document-viewer.service';
import { JobDetailsComponent } from './job-details.component';
import { Job } from './models/job.models';

const API = `${environment.apiUrl}/jobs/j1`;
const FILE = { id: 'f1', filename: 'acme-resume.pdf', size_bytes: 10, created_at: '2026-12-20T00:00:00Z' };

describe('JobDetailsComponent', () => {
  let fixture: ComponentFixture<JobDetailsComponent>;
  let http: HttpTestingController;

  function open(job: Partial<Job>): void {
    TestBed.configureTestingModule({
      imports: [JobDetailsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(JobDetailsComponent);
    fixture.componentRef.setInput('jobId', 'j1');
    fixture.detectChanges();
    http.expectOne(API).flush({ id: 'j1', company: 'Acme', role: 'Dev', status: 'saved', match_score: null, ...job });
    fixture.detectChanges();
    http.expectOne((r) => r.url === `${environment.apiUrl}/files`).flush([]);
    fixture.detectChanges();
  }

  function button(label: string): HTMLButtonElement | undefined {
    const buttons = fixture.nativeElement.querySelectorAll('button') as NodeListOf<HTMLButtonElement>;
    return Array.from(buttons).find((b) => b.textContent!.trim() === label);
  }

  afterEach(() => http.verify());

  it('makes a PDF from the saved text', () => {
    open({ resume_text: '# Me' });
    expect(button('Preview PDF')).toBeUndefined();
    button('Download PDF')!.click();
    expect(http.expectOne(`${API}/pdf/resume`).request.responseType).toBe('blob');
  });

  it('explains why a PDF could not be made', async () => {
    open({ resume_text: '# Me' });
    button('Download PDF')!.click();
    const body = new Blob([JSON.stringify({ detail: 'This text has letters' })]);
    http.expectOne(`${API}/pdf/resume`).flush(body, { status: 400, statusText: 'Bad Request' });
    await new Promise((resolve) => setTimeout(resolve, 20));
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="alert"]').textContent).toContain('This text has letters');
    expect(button('Download PDF')!.disabled).toBeFalse();
  });

  it('offers the PDF the bot sent, only for its own document', () => {
    open({ resume_file: FILE, resume_text: '# Me' });
    button('Preview PDF')!.click();
    expect(TestBed.inject(DocumentViewerService).config()?.documentId).toBe('f1');
    button('Download PDF')!.click();
    http.expectOne(`${environment.apiUrl}/files/f1/content`);
    expect(button('PDF from text')).toBeDefined();

    button('Cover letter')!.click();
    fixture.detectChanges();
    expect(button('Preview PDF')).toBeUndefined();
    expect(fixture.nativeElement.textContent).toContain('Nothing saved yet');
  });
});
