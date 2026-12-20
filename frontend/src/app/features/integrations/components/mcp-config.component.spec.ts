import { TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';
import { IntegrationsService, McpKey, McpStatus } from '../services/integrations.service';
import { McpConfigComponent } from './mcp-config.component';

const key = (over: Partial<McpKey> = {}): McpKey => ({
  id: 'k1',
  name: 'Laptop',
  domains: ['calendar', 'tasks'],
  write: false,
  created_at: '2026-01-01T00:00:00Z',
  expires_at: '2999-01-01T00:00:00Z',
  ...over,
});

const status = (over: Partial<McpStatus> = {}): McpStatus => ({
  enabled: true,
  url: 'https://lifeos.example.org/mcp',
  domains: [
    { name: 'calendar', writable: true, private: false },
    { name: 'habits', writable: true, private: false },
    { name: 'health', writable: true, private: true },
    { name: 'qa', writable: true, private: true },
    { name: 'tasks', writable: true, private: false },
  ],
  keys: [],
  ...over,
});

describe('McpConfigComponent', () => {
  let integrations: jasmine.SpyObj<IntegrationsService>;

  function create(chatgpt = false) {
    const fixture = TestBed.createComponent(McpConfigComponent);
    fixture.componentInstance.chatgpt = chatgpt;
    fixture.componentInstance.displayName = chatgpt ? 'ChatGPT (MCP)' : 'Claude (MCP)';
    fixture.componentInstance.description = chatgpt ? 'Connect securely' : 'Let Claude read your data';
    fixture.detectChanges();
    return fixture;
  }

  beforeEach(() => {
    integrations = jasmine.createSpyObj('IntegrationsService', [
      'getMcp', 'createMcpKey', 'revokeMcpKey', 'getChatGPTMcp', 'createChatGPTClient', 'revokeChatGPTClient',
    ]);
    integrations.getMcp.and.returnValue(of(status()));
    TestBed.configureTestingModule({
      imports: [McpConfigComponent],
      providers: [{ provide: IntegrationsService, useValue: integrations }],
    });
  });

  it('explains how to turn MCP on and offers no key form while it is off', () => {
    integrations.getMcp.and.returnValue(of(status({ enabled: false, url: null, domains: [] })));
    const el: HTMLElement = create().nativeElement;
    expect(el.querySelector('[data-testid="mcp-off"]')?.textContent).toContain('MCP_ENABLED=true');
    expect(el.querySelector('#mcp-name')).toBeNull();
  });

  it('creates a read-only key by default and shows it only until dismissed', () => {
    integrations.createMcpKey.and.returnValue(of({ ...key(), key: 'los_secret' }));
    const fixture = create();
    fixture.componentInstance.toggle('calendar');
    fixture.componentInstance.toggle('habits');
    fixture.componentInstance.create();
    fixture.detectChanges();
    expect(integrations.createMcpKey).toHaveBeenCalledWith({
      name: 'Claude',
      domains: ['tasks', 'habits'],
      write: false,
      expires_in_days: 90,
    });
    expect(fixture.nativeElement.textContent).toContain(
      'claude mcp add --transport http --scope user lifeos https://lifeos.example.org/mcp --header "Authorization: Bearer los_secret"',
    );
    fixture.componentInstance.created.set(null);
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).not.toContain('los_secret');
  });

  it('marks private areas, leaves them off and explains them once ticked', () => {
    const fixture = create();
    const el: HTMLElement = fixture.nativeElement;
    const health = [...el.querySelectorAll('fieldset label')].find((l) => l.textContent?.includes('health'))!;
    expect(health.textContent).toContain('(private)');
    expect(health.querySelector('input')!.checked).toBeFalse();
    expect(el.querySelector('[data-testid="mcp-private"]')).toBeNull();
    health.querySelector('input')!.click();
    fixture.detectChanges();
    expect(el.querySelector('[data-testid="mcp-private"]')?.textContent).toContain('your health records');
    expect(el.textContent).not.toContain('deep personal');
    fixture.componentInstance.toggle('qa');
    fixture.detectChanges();
    expect(el.querySelector('[data-testid="mcp-private"]')?.textContent).toContain('your health, Q&A records');
    expect(el.textContent).toContain('Q&A includes deep personal entries');
  });

  it('selects every area at once and clears them again', () => {
    const fixture = create();
    const el: HTMLElement = fixture.nativeElement;
    const button = el.querySelector<HTMLButtonElement>('[data-testid="mcp-select-all"]')!;
    const ticked = () => [...el.querySelectorAll<HTMLInputElement>('fieldset input')].map((i) => i.checked);
    expect(button.textContent).toContain('Select all');
    button.click();
    fixture.detectChanges();
    expect(ticked()).toEqual([true, true, true, true, true]);
    expect(button.textContent).toContain('Clear all');
    expect(el.querySelector('[data-testid="mcp-private"]')?.textContent).toContain('health, Q&A');
    button.click();
    fixture.detectChanges();
    expect(ticked()).toEqual([false, false, false, false, false]);
    expect(button.textContent).toContain('Select all');
  });

  it('counts only keys that still work', () => {
    const keys = [key(), key({ id: 'k2', name: 'Old', expires_at: '2020-01-01T00:00:00Z' })];
    integrations.getMcp.and.returnValue(of(status({ keys })));
    const el: HTMLElement = create().nativeElement;
    expect(el.textContent).toContain('1 active key');
    expect(el.querySelectorAll('[data-testid="mcp-keys"] li')[1].textContent).toContain('expired');
  });

  it('revokes only after confirmation', () => {
    integrations.revokeMcpKey.and.returnValue(of(undefined));
    const fixture = create();
    const ask = spyOn(window, 'confirm').and.returnValue(false);
    fixture.componentInstance.revoke(key());
    expect(integrations.revokeMcpKey).not.toHaveBeenCalled();
    ask.and.returnValue(true);
    fixture.componentInstance.revoke(key());
    expect(integrations.revokeMcpKey).toHaveBeenCalledOnceWith('k1');
    expect(integrations.getMcp).toHaveBeenCalledTimes(2);
  });

  it('shows a failure and allows another try', () => {
    integrations.createMcpKey.and.returnValue(throwError(() => new Error('down')));
    const fixture = create();
    fixture.componentInstance.create();
    expect(fixture.componentInstance.error()).toBeTruthy();
    expect(fixture.componentInstance.busy()).toBeFalse();
  });

  it('points the ChatGPT card to the shared MCP switch when unavailable', () => {
    integrations.getChatGPTMcp.and.returnValue(of(status({ enabled: false, url: null, domains: [] })));
    const el: HTMLElement = create(true).nativeElement;
    const message = el.querySelector('[data-testid="mcp-off"]')!;
    expect(message.querySelectorAll('code').length).toBe(1);
    expect(message.textContent).toContain('MCP_ENABLED=true');
    expect(message.textContent).toContain('HTTPS');
    expect(el.querySelector('#chatgpt-mcp-name')).toBeNull();
  });

  it('creates a separate OAuth client with no default access and clears its secret on Done', () => {
    integrations.getChatGPTMcp.and.returnValue(of(status()));
    integrations.createChatGPTClient.and.returnValue(of({ ...key(), client_secret: 'test-only' }));
    const fixture = create(true);
    const el: HTMLElement = fixture.nativeElement;
    expect(el.querySelector('#chatgpt-mcp-name')).toBeTruthy();
    expect(el.querySelectorAll('fieldset input:checked').length).toBe(0);
    expect(el.textContent).toContain('https://lifeos.example.org/mcp');
    expect(el.textContent).not.toContain('Claude');
    fixture.componentInstance.toggle('tasks');
    fixture.componentInstance.create();
    fixture.detectChanges();
    expect(integrations.createChatGPTClient).toHaveBeenCalledOnceWith({
      name: 'ChatGPT', domains: ['tasks'], write: false, expires_in_days: 90,
    });
    expect(integrations.createMcpKey).not.toHaveBeenCalled();
    expect(el.textContent).toContain('Copy client secret');
    expect(el.textContent).toContain('lifeos offline_access');
    expect(el.textContent).not.toContain('test-only');
    el.querySelector<HTMLButtonElement>('[data-testid="chatgpt-setup"] .btn-primary')!.click();
    fixture.detectChanges();
    expect(fixture.componentInstance.registered()).toBeNull();
    expect(el.textContent).not.toContain('Copy client secret');
  });

  it('registers the exact callback copied from ChatGPT', () => {
    integrations.getChatGPTMcp.and.returnValue(of(status()));
    integrations.createChatGPTClient.and.returnValue(of({ ...key(), client_secret: 'test-only' }));
    const fixture = create(true);
    const callback = 'https://chatgpt.com/connector/oauth/-example_1';
    const input = fixture.nativeElement.querySelector('#chatgpt-callback');
    input.value = callback;
    input.dispatchEvent(new Event('input'));
    fixture.componentInstance.toggle('tasks');
    fixture.componentInstance.create();
    expect(integrations.createChatGPTClient).toHaveBeenCalledWith(jasmine.objectContaining({ redirect_uri: callback }));
    expect(fixture.componentInstance.callback).toBe('');
  });

  it('keeps registration distinct from authorization and revokes only the chosen ChatGPT client', () => {
    integrations.getChatGPTMcp.and.returnValue(of(status({ keys: [key({ authorized: false })] })));
    integrations.revokeChatGPTClient.and.returnValue(of(undefined));
    const fixture = create(true);
    expect(fixture.nativeElement.textContent).toContain('Awaiting authorization');
    expect(fixture.nativeElement.textContent).toContain('Not connected');
    expect(fixture.componentInstance.statusLabel(status({ keys: [key({ authorized: true })] }))).toBe('Authorized');
    spyOn(window, 'confirm').and.returnValue(true);
    fixture.componentInstance.revoke(key());
    expect(integrations.revokeChatGPTClient).toHaveBeenCalledWith('k1');
    expect(integrations.revokeMcpKey).not.toHaveBeenCalled();
  });
});
