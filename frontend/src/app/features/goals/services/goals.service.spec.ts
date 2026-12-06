import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { environment } from '../../../../environments/environment';
import { GoalsService } from './goals.service';

describe('GoalsService', () => {
  let service: GoalsService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    service = TestBed.inject(GoalsService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('filters the list by linked habit', () => {
    service.list({ habitId: 'h1', limit: 100 }).subscribe((page) => expect(page.total).toBe(3));
    const req = http.expectOne((r) => r.url === `${environment.apiUrl}/goals`);
    expect(req.request.params.get('habit_id')).toBe('h1');
    expect(req.request.params.get('limit')).toBe('100');
    req.flush([], { headers: { 'X-Total-Count': '3' } });
  });

  it('ticks an item done', () => {
    service.updateItem('g1', 'i1', { is_done: true }).subscribe();
    const req = http.expectOne(`${environment.apiUrl}/goals/g1/items/i1`);
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body).toEqual({ is_done: true });
    req.flush({});
  });

  it('links and unlinks a routine', () => {
    service.link('g1', 'routines', 'r1').subscribe();
    expect(http.expectOne(`${environment.apiUrl}/goals/g1/routines/r1`).request.method).toBe('PUT');
    service.unlink('g1', 'routines', 'r1').subscribe();
    expect(http.expectOne(`${environment.apiUrl}/goals/g1/routines/r1`).request.method).toBe('DELETE');
  });
});
