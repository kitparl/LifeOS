import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';
import { AuthService } from '../../../core/services/auth.service';
import { ChatGPTConsent, IntegrationsService } from '../services/integrations.service';
import { ChatGPTConsentComponent } from './chatgpt-consent.component';

describe('ChatGPTConsentComponent', () => {
  const review: ChatGPTConsent = {
    client: {
      id: 'test', name: 'My Plus account', domains: ['qa'], write: false,
      created_at: '2026-01-01T00:00:00Z', expires_at: '2027-01-01T00:00:00Z',
    },
    offline: true, redirect: null,
  };
  let integrations: jasmine.SpyObj<IntegrationsService>;

  beforeEach(() => {
    integrations = jasmine.createSpyObj('IntegrationsService', ['chatGPTConsent']);
    integrations.chatGPTConsent.and.returnValue(of(review));
    TestBed.configureTestingModule({
      imports: [ChatGPTConsentComponent],
      providers: [
        { provide: AuthService, useValue: { user: signal({ email: 'alice@example.org' }) } },
        { provide: IntegrationsService, useValue: integrations },
      ],
    });
  });

  it('requires an explicit decision after displaying permissions and the account', () => {
    const fixture = TestBed.createComponent(ChatGPTConsentComponent);
    Object.defineProperty(fixture.componentInstance, 'framed', { value: false });
    fixture.detectChanges();
    const el: HTMLElement = fixture.nativeElement;
    expect(el.textContent).toContain('alice@example.org');
    expect(el.textContent).toContain('My Plus account');
    expect(el.textContent).toContain('deep personal');
    expect(el.textContent).toContain('renew access');
    expect(integrations.chatGPTConsent).toHaveBeenCalledOnceWith(jasmine.any(String), 'review');
    el.querySelector<HTMLButtonElement>('.btn-secondary')!.click();
    expect(integrations.chatGPTConsent).toHaveBeenCalledWith(jasmine.any(String), 'deny');
  });

  it('blocks consent when embedded in a frame', () => {
    const fixture = TestBed.createComponent(ChatGPTConsentComponent);
    Object.defineProperty(fixture.componentInstance, 'framed', { value: true });
    fixture.detectChanges();
    expect(integrations.chatGPTConsent).not.toHaveBeenCalled();
    expect(fixture.nativeElement.querySelector('button')).toBeNull();
  });

  it('offers no grant when the server rejects the request', () => {
    integrations.chatGPTConsent.and.returnValue(throwError(() => new Error('invalid')));
    const fixture = TestBed.createComponent(ChatGPTConsentComponent);
    Object.defineProperty(fixture.componentInstance, 'framed', { value: false });
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role=alert]')).toBeTruthy();
    expect(fixture.nativeElement.querySelector('button')).toBeNull();
  });
});
