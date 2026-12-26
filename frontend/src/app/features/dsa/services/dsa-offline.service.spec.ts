import { TestBed } from '@angular/core/testing';
import { SwUpdate } from '@angular/service-worker';
import { DsaOfflineService, OFFLINE_LIST_URL } from './dsa-offline.service';

const SAVED_KEY = 'lifeos-dsa-offline-saved-at';
const files = ['/dsa/index.html', '/dsa/_lessons/lessons.js', '/dsa/pattern/01-two-pointers/3sum.html'];

describe('DsaOfflineService', () => {
  let service: DsaOfflineService;
  let fetchSpy: jasmine.Spy;
  let fetched: string[];

  const ok = (body: unknown = '') => Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));

  beforeEach(() => {
    localStorage.removeItem(SAVED_KEY);
    TestBed.configureTestingModule({ providers: [{ provide: SwUpdate, useValue: { isEnabled: true } }] });
    service = TestBed.inject(DsaOfflineService);
    service.isControlled = () => true;
    service.isStored = () => Promise.resolve(true);
    fetched = [];
    fetchSpy = spyOn(window, 'fetch').and.callFake((input: RequestInfo | URL) => {
      const url = String(input);
      fetched.push(url);
      return url === OFFLINE_LIST_URL ? ok(files) : ok();
    });
  });

  afterEach(() => localStorage.removeItem(SAVED_KEY));

  it('is unsupported when the service worker does not control the page', async () => {
    service.isControlled = () => false;
    await service.init();
    expect(service.status()).toBe('unsupported');
    await service.save();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('is idle until saved, and saved only while the copy is still stored', async () => {
    await service.init();
    expect(service.status()).toBe('idle');

    localStorage.setItem(SAVED_KEY, JSON.stringify('2026-12-26T10:00:00.000Z'));
    await service.init();
    expect(service.status()).toBe('saved');
    expect(service.savedAt()).toBe('2026-12-26T10:00:00.000Z');

    service.isStored = () => Promise.resolve(false);
    await service.init();
    expect(service.status()).withContext('the cache was wiped').toBe('idle');
    expect(service.savedAt()).toBeNull();
  });

  it('fetches every listed file once and remembers when', async () => {
    await service.init();
    await service.save();
    expect(fetched.sort()).toEqual([OFFLINE_LIST_URL, ...files].sort());
    expect(service.progress()).toEqual({ done: 3, total: 3 });
    expect(service.status()).toBe('saved');
    expect(service.savedAt()).not.toBeNull();
    expect(JSON.parse(localStorage.getItem(SAVED_KEY) ?? 'null')).toBe(service.savedAt());
  });

  it('reports an error and keeps no date when a file fails', async () => {
    fetchSpy.and.callFake((input: RequestInfo | URL) => {
      const url = String(input);
      if (url === OFFLINE_LIST_URL) return ok(files);
      return url.endsWith('3sum.html') ? Promise.resolve(new Response('', { status: 503 })) : ok();
    });
    await service.init();
    await service.save();
    expect(service.status()).toBe('error');
    expect(service.progress()).toEqual({ done: 3, total: 3 });
    expect(localStorage.getItem(SAVED_KEY)).toBeNull();
  });

  it('ignores a second save while one is running', async () => {
    await service.init();
    const first = service.save();
    await service.save();
    await first;
    expect(fetched.filter((url) => url === OFFLINE_LIST_URL).length).toBe(1);
  });
});
