import { DatePipe } from '@angular/common';
import { Component, effect, inject, signal, untracked } from '@angular/core';
import { AuthService } from '../../../core/services/auth.service';
import { apiErrorMessage } from '../../../core/utils/http';
import { LoginComponent } from '../../auth/login.component';
import { ChatGPTConsent, IntegrationsService } from '../services/integrations.service';

@Component({
  selector: 'app-chatgpt-consent',
  standalone: true,
  imports: [DatePipe, LoginComponent],
  template: `
    @if (framed) {
      <p class="p-4">Open this request in a separate window.</p>
    } @else if (!auth.user()) {
      <app-login [stayOnPage]="true" />
    } @else {
      <main class="h-dvh overflow-y-auto flex flex-col items-center p-4">
        <section class="panel max-w-md w-full my-auto space-y-4 text-sm">
          <h1 class="text-lg font-medium">Connect ChatGPT to LifeOS</h1>
          <p class="break-all" style="color: var(--text-muted)">Signed in as {{ auth.user()?.email }}</p>
          @let details = review();
          @if (error()) {
            <p role="alert" style="color: var(--danger)">{{ error() }}</p>
          } @else if (details) {
            <p>Only allow this if you started the connection in ChatGPT.</p>
            <div class="space-y-1">
              <p class="font-medium break-all">{{ details.client.name }}</p>
              <p>ChatGPT can {{ details.client.write ? 'read and change' : 'read' }}
                your {{ details.client.domains.join(', ') }} records.</p>
              <p>It can also read your local time and timezone.</p>
              @if (details.client.domains.includes('qa')) {
                <p style="color: var(--warning)">Q&amp;A includes deep personal entries.</p>
              }
              @if (details.offline) {
                <p>ChatGPT can renew access while you are away.</p>
              }
              <p>Access expires {{ details.client.expires_at | date: 'mediumDate' }}.
                You can revoke it earlier in Integrations.</p>
            </div>
            <div class="flex justify-end gap-2">
              <button type="button" class="btn-secondary" [disabled]="busy()" (click)="submit('deny')">Deny</button>
              <button type="button" class="btn-primary" [disabled]="busy()" (click)="submit('allow')">Allow access</button>
            </div>
          } @else {
            <p>Checking the connection…</p>
          }
        </section>
      </main>
    }
  `,
})
export class ChatGPTConsentComponent {
  readonly auth = inject(AuthService);
  private readonly integrations = inject(IntegrationsService);
  readonly framed = window.top !== window.self;
  private readonly query = window.location.search.slice(1);
  readonly review = signal<ChatGPTConsent | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');

  constructor() {
    effect((onCleanup) => {
      const user = this.auth.user();
      this.review.set(null);
      if (!user || this.framed) return;
      const request = untracked(() => this.submit('review'));
      onCleanup(() => request.unsubscribe());
    });
  }

  submit(decision: 'review' | 'allow' | 'deny') {
    this.busy.set(true);
    this.error.set('');
    return this.integrations.chatGPTConsent(this.query, decision).subscribe({
      next: (response) => {
        if (response.redirect) {
          window.location.replace(response.redirect);
          return;
        }
        this.review.set(response);
        this.busy.set(false);
      },
      error: (err) => {
        this.error.set(apiErrorMessage(err, 'Start a new connection from ChatGPT and try again.'));
        this.busy.set(false);
      },
    });
  }
}
