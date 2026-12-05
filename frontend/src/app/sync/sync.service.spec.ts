import { HttpClient, HttpErrorResponse, HttpHeaders, HttpResponse, provideHttpClient } from '@angular/common/http';
import { signal } from '@angular/core';
import { AuthService } from '../core/services/auth.service';
import { TestBed } from '@angular/core/testing';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { of, throwError } from 'rxjs';
import { environment } from '../../environments/environment';
import { lifeosDb } from './lifeos-db';
import { SyncService } from './sync.service';

describe('SyncService', () => {
  let service: SyncService;
  let http: HttpClient;
  let httpMock: HttpTestingController;
  const user = signal<{ id: string } | null>(null);

  beforeEach(async () => {
    await lifeosDb.syncOperations.clear();
    TestBed.resetTestingModule();
    user.set({ id: 'account-1' });
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), SyncService, { provide: AuthService, useValue: { user } }],
    });
    service = TestBed.inject(SyncService);
    http = TestBed.inject(HttpClient);
    httpMock = TestBed.inject(HttpTestingController);
    service.online.set(true);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should report offline status when navigator is offline', () => {
    service.online.set(false);
    expect(service.status()).toBe('offline');
  });

  it('queues only complete preferences writes', () => {
    expect(service.canQueue('POST', `${environment.apiUrl}/tasks`, { title: 'Test' })).toBeFalse();
    expect(service.canQueue('PUT', `${environment.apiUrl}/preferences/nav`, { value: {} })).toBeTrue();
  });

  it('should enqueue operations', async () => {
    await service.enqueue('account-1', `${environment.apiUrl}/preferences/nav`, { value: {} });
    await service.refreshPendingCount();
    expect(service.pendingCount()).toBe(1);
    expect(service.pendingSummary()).toContain('PUT');
  });

  it('should drop non-retryable 404 operations during flush', async () => {
    const url = `${environment.apiUrl}/preferences/nav`;
    await service.enqueue('account-1', url, { value: {} });

    spyOn(http, 'request').and.returnValue(
      throwError(
        () => new HttpErrorResponse({ status: 404, statusText: 'Not Found', url }),
      ),
    );

    await service.flush();

    expect(service.pendingCount()).toBe(0);
    expect(service.status()).toBe('error');
  });

  it('should clear queue after successful replay', async () => {
    const url = `${environment.apiUrl}/preferences/nav`;
    await service.enqueue('account-1', url, { value: { visible: ['dashboard'] } });

    spyOn(http, 'request').and.returnValue(
      of(new HttpResponse({ status: 200, headers: new HttpHeaders({ 'X-Sync-Replay': '1' }) })),
    );

    await service.flush();

    expect(service.pendingCount()).toBe(0);
    expect(service.status()).toBe('synced');
  });

  it('bypasses the offline queue for planner requests', () => {
    expect(service.canCache(`${environment.apiUrl}/planner/nodes/x/content`)).toBeFalse();
  });
  it('keeps a queued write with its original account across an account switch', async () => {
    await service.enqueue('account-1', `${environment.apiUrl}/preferences/nav`, { value: [] });
    user.set({ id: 'account-2' });
    const replay = spyOn(http, 'request');
    await service.flush();
    await service.refreshPendingCount();
    expect(replay).not.toHaveBeenCalled();
    expect(service.pendingCount()).toBe(0);
    expect(await lifeosDb.syncOperations.count()).toBe(1);
  });
});
