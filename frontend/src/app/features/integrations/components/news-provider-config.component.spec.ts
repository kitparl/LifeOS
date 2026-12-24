import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { IntegrationsService, NewsProviderConfigStatus } from '../services/integrations.service';
import { NewsProviderConfigComponent } from './news-provider-config.component';

const status = (over: Partial<NewsProviderConfigStatus> = {}): NewsProviderConfigStatus => ({
  connection_id: 'c1',
  enabled: true,
  status: 'connected',
  configured: true,
  keys: [
    { id: 'k1', masked: '****1234', state: 'quota_exhausted', retry_at: '2999-01-01T00:00:00Z', quota_remaining: 0, quota_limit: 3000, quota_renews_at: '2999-01-01T00:00:00Z' },
    { id: 'k2', masked: '****5678', state: 'ok', retry_at: null, quota_remaining: null, quota_limit: null, quota_renews_at: null },
  ],
  last_tested_at: null,
  last_test_ok: null,
  public_access: false,
  can_share: false,
  ...over,
});

describe('NewsProviderConfigComponent', () => {
  let integrations: jasmine.SpyObj<IntegrationsService>;

  function create() {
    const fixture = TestBed.createComponent(NewsProviderConfigComponent);
    fixture.componentInstance.provider = 'freenewsapi';
    fixture.componentInstance.displayName = 'FreeNewsAPI';
    fixture.componentInstance.description = 'Live news feed';
    fixture.detectChanges();
    return fixture;
  }

  beforeEach(() => {
    integrations = jasmine.createSpyObj('IntegrationsService', [
      'getNewsProvider',
      'saveNewsProviderConfig',
      'removeNewsProviderKey',
      'testNewsProviderKey',
      'testNewsProvider',
    ]);
    integrations.getNewsProvider.and.returnValue(of(status()));
    TestBed.configureTestingModule({
      imports: [NewsProviderConfigComponent],
      providers: [{ provide: IntegrationsService, useValue: integrations }],
    });
  });

  it('lists the keys in order with their state', () => {
    const fixture = create();
    const rows = fixture.nativeElement.querySelectorAll('[data-testid="news-provider-keys"] li');
    expect(rows.length).toBe(2);
    expect(rows[0].textContent).toContain('****1234');
    expect(rows[0].textContent).toContain('Quota used up');
    expect(rows[0].textContent).toContain('0 of 3,000 requests left');
    expect(rows[1].textContent).toContain('Active');
    expect(rows[1].textContent).not.toContain('requests left'); // quota unknown until the key is used or tested
  });

  it('adds a key and shows the updated list', () => {
    const updated = status({ keys: [...status().keys, { id: 'k3', masked: '****9012', state: 'ok', retry_at: null, quota_remaining: null, quota_limit: null, quota_renews_at: null }] });
    integrations.saveNewsProviderConfig.and.returnValue(of(updated));
    const fixture = create();
    fixture.componentInstance.keyInput = ' new-key-9012 ';
    fixture.componentInstance.addKey();
    expect(integrations.saveNewsProviderConfig).toHaveBeenCalledWith('freenewsapi', { api_key: 'new-key-9012' });
    expect(fixture.componentInstance.config()?.keys.length).toBe(3);
    expect(fixture.componentInstance.keyInput).toBe('');
  });

  it('refuses a blank key without calling the API', () => {
    const fixture = create();
    fixture.componentInstance.keyInput = '   ';
    fixture.componentInstance.addKey();
    expect(integrations.saveNewsProviderConfig).not.toHaveBeenCalled();
    expect(fixture.componentInstance.message()).toBe('Paste an API key first');
  });

  it('tests a single key and shows the result', () => {
    integrations.testNewsProviderKey.and.returnValue(of({ ok: true, detail: '****5678 is active · 2,500 of 3,000 requests left' }));
    const fixture = create();
    const buttons = fixture.nativeElement.querySelectorAll('[data-testid="news-provider-key-test"]');
    expect(buttons.length).toBe(2);
    buttons[1].click();
    expect(integrations.testNewsProviderKey).toHaveBeenCalledWith('freenewsapi', 'k2');
    expect(fixture.componentInstance.message()).toContain('****5678 is active');
    expect(fixture.componentInstance.ok()).toBeTrue();
    expect(integrations.getNewsProvider).toHaveBeenCalledTimes(2); // reloaded to show the refreshed quota
  });

  it('offers public access to admins only', () => {
    const toggle = '[data-testid="news-provider-public-access"]';
    expect(create().nativeElement.querySelector(toggle)).toBeNull();

    integrations.getNewsProvider.and.returnValue(of(status({ can_share: true })));
    integrations.saveNewsProviderConfig.and.returnValue(of(status({ can_share: true, public_access: true })));
    const fixture = create();
    fixture.nativeElement.querySelector(toggle).click();
    expect(integrations.saveNewsProviderConfig).toHaveBeenCalledWith('freenewsapi', { public_access: true });
  });

  it('removes a single key by id', () => {
    integrations.removeNewsProviderKey.and.returnValue(of(status({ keys: [status().keys[1]] })));
    const fixture = create();
    fixture.componentInstance.removeKey(status().keys[0]);
    expect(integrations.removeNewsProviderKey).toHaveBeenCalledWith('freenewsapi', 'k1');
    expect(fixture.componentInstance.config()?.keys.map((k) => k.id)).toEqual(['k2']);
  });
});
