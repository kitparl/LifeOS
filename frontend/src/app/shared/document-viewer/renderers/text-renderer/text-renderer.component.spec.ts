import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ChangeDetectionStrategy, Component, Input } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { environment } from '../../../../../environments/environment';
import { TextRendererComponent } from './text-renderer.component';

@Component({
  standalone: true,
  imports: [TextRendererComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<app-text-renderer documentId="doc-1" [previewType]="previewType" />`,
})
class OnPushHostComponent {
  @Input() previewType: 'text' | 'csv' | 'markdown' = 'text';
}

describe('TextRendererComponent inside an OnPush parent', () => {
  let fixture: ComponentFixture<OnPushHostComponent>;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [OnPushHostComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  function render(previewType: 'text' | 'csv' | 'markdown'): HTMLElement {
    fixture = TestBed.createComponent(OnPushHostComponent);
    fixture.componentRef.setInput('previewType', previewType);
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  function respond(body: string, status = 200): void {
    http
      .expectOne(`${environment.apiUrl}/files/doc-1/preview`)
      .flush(body, { status, statusText: status === 200 ? 'OK' : 'Error' });
    fixture.detectChanges();
  }

  it('replaces Loading… with plain text', () => {
    const el = render('text');
    expect(el.textContent).toContain('Loading…');

    respond('hello from a text file');

    expect(el.textContent).not.toContain('Loading…');
    expect(el.querySelector('pre')?.textContent).toBe('hello from a text file');
  });

  it('renders markdown', () => {
    const el = render('markdown');
    respond('# Title');
    expect(el.querySelector('.markdown-body h1')?.textContent).toContain('Title');
  });

  it('renders CSV as a table', () => {
    const el = render('csv');
    respond('name,note\r\nAda,"says ""hi"", twice"\r\n');
    const cells = Array.from(el.querySelectorAll('th, td'), (cell) => cell.textContent);
    expect(cells).toEqual(['name', 'note', 'Ada', 'says "hi", twice']);
  });

  it('shows an error when the request fails', () => {
    const el = render('text');
    respond('nope', 500);
    expect(el.textContent).toContain('Could not load this file.');
    expect(el.textContent).not.toContain('Loading…');
  });
});
