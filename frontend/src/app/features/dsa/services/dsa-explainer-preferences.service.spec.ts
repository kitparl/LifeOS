import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { STORAGE_ACCOUNT_ID } from '../../../core/services/preferences-sync';
import { environment } from '../../../../environments/environment';
import { DsaExplainerPreferencesService } from './dsa-explainer-preferences.service';

const url = `${environment.apiUrl}/preferences/dsa-explainer`;
const cacheKey = 'lifeos-dsa-explainer-prefs:user-1';

describe('DsaExplainerPreferencesService', () => {
  let service: DsaExplainerPreferencesService;
  let http: HttpTestingController;

  beforeEach(() => {
    localStorage.removeItem(cacheKey);
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: STORAGE_ACCOUNT_ID, useValue: signal('user-1') },
      ],
    });
    service = TestBed.inject(DsaExplainerPreferencesService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
    localStorage.removeItem(cacheKey);
  });

  const respond = (value: unknown) => http.expectOne(url).flush({ key: 'dsa-explainer', value, updated_at: null });

  it('is English until the user chooses, and ignores unknown values', () => {
    service.init();
    respond(null);
    expect(service.language()).toBe('en');
    service.init();
    respond({ language: 'fr' });
    expect(service.language()).toBe('en');
  });

  it('follows the choice saved in the account', () => {
    service.init();
    respond({ language: 'hi' });
    expect(service.language()).toBe('hi');
  });

  it('saves a choice to the account and uses the cached one when offline', () => {
    service.setLanguage('hi');
    const put = http.expectOne(url);
    expect(put.request.method).toBe('PUT');
    expect(put.request.body).toEqual({ value: { language: 'hi' } });
    put.flush({});

    service.init();
    expect(service.language()).toBe('hi');
    http.expectOne(url).error(new ProgressEvent('offline'));
    expect(service.language()).toBe('hi');
  });

  it('keeps a choice made while the saved one is still loading', () => {
    service.init();
    const get = http.expectOne(url);
    service.setLanguage('hi');
    http.expectOne((req) => req.method === 'PUT').flush({});
    get.flush({ key: 'dsa-explainer', value: { language: 'en' }, updated_at: null });
    expect(service.language()).toBe('hi');
  });
});
