import { DatePipe } from '@angular/common';
import { Component, Input, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { apiErrorMessage } from '../../../core/utils/http';
import { CopyButtonComponent } from '../../developer/shared/copy-button.component';
import { IntegrationsService, McpKey, McpKeyCreated, McpKeyDays, McpStatus } from '../services/integrations.service';

const DOMAIN_LABELS: Record<string, string> = { dsa: 'DSA', qa: 'Q&A' };

/** Creates and revokes the keys Claude uses to reach LifeOS. A new key is shown once, right after it is created. */
@Component({
  selector: 'app-mcp-config',
  standalone: true,
  imports: [DatePipe, FormsModule, CopyButtonComponent],
  host: { class: 'contents' },
  template: `
    <div id="mcp" class="panel text-sm">
      <div class="flex items-start justify-between gap-2">
        <div>
          <p class="font-medium">{{ displayName }}</p>
          <p class="text-gray-600 text-xs mt-1">{{ description }}</p>
        </div>
        @if (status(); as s) {
          <span class="text-xs shrink-0" [style.color]="s.enabled && s.keys.length ? 'var(--success)' : 'var(--text-muted)'">
            {{ statusLabel(s) }}
          </span>
        }
      </div>

      @if (status(); as s) {
        @if (!s.enabled) {
          <p class="text-xs mt-3" style="color: var(--text-muted)" data-testid="mcp-off">
            Off on this server. Set <code>MCP_ENABLED=true</code> and <code>PUBLIC_BASE_URL</code> in
            <code>backend/.env</code>, then restart LifeOS.
          </p>
        }

        @if (created(); as c) {
          <div class="mt-3 flex flex-col gap-2 text-xs" data-testid="mcp-new-key">
            <p style="color: var(--warning)">Copy this now. The key is not shown again.</p>
            <div>
              <p class="font-medium">Claude Code</p>
              <p style="color: var(--text-muted)">Run in a terminal:</p>
              <code class="block break-all my-1">{{ command(c) }}</code>
              <app-copy-button label="Copy command" [text]="command(c)" />
            </div>
            <div>
              <p class="font-medium">Claude app or claude.ai</p>
              <p style="color: var(--text-muted)">
                Add a custom connector with the URL <code class="break-all">{{ s.url }}</code> and a request header named
                <code>Authorization</code> with this value:
              </p>
              <code class="block break-all my-1">Bearer {{ c.key }}</code>
              <app-copy-button label="Copy header value" [text]="'Bearer ' + c.key" />
            </div>
            <button type="button" class="btn-primary text-xs self-start" (click)="created.set(null)">Done</button>
          </div>
        }

        @if (s.keys.length) {
          <ul class="mt-3 flex flex-col gap-1 text-xs" data-testid="mcp-keys">
            @for (k of s.keys; track k.id) {
              <li class="flex items-center justify-between gap-2">
                <span>
                  {{ k.name }}
                  <span class="block" style="color: var(--text-muted)">
                    {{ k.domains.join(', ') }} · {{ k.write ? 'read and write' : 'read only' }} ·
                    @if (isExpired(k)) {
                      <span style="color: var(--danger)">expired</span>
                    } @else {
                      expires {{ k.expires_at | date: 'mediumDate' }}
                    }
                  </span>
                </span>
                <button
                  type="button"
                  class="text-xs shrink-0"
                  style="color: var(--danger)"
                  [disabled]="busy()"
                  [attr.aria-label]="'Revoke ' + k.name"
                  (click)="revoke(k)"
                >
                  Revoke
                </button>
              </li>
            }
          </ul>
        }

        @if (s.enabled && !created()) {
          <details class="mt-3 text-xs" [open]="!s.keys.length">
            <summary class="cursor-pointer font-medium">New key</summary>
            <div class="mt-3 flex flex-col gap-2">
              <div class="flex flex-col gap-1">
                <label class="form-label" for="mcp-name">Name</label>
                <input id="mcp-name" class="input-field" maxlength="60" autocomplete="off" [(ngModel)]="name" />
              </div>
              <fieldset class="flex flex-wrap gap-3">
                <legend class="form-label">Claude can see</legend>
                @for (d of s.domains; track d.name) {
                  <label class="flex items-center gap-2 capitalize">
                    <input type="checkbox" [checked]="selected.has(d.name)" (change)="toggle(d.name)" />
                    {{ domainLabel(d.name) }}
                    @if (d.private) {
                      <span class="normal-case" style="color: var(--warning)">(private)</span>
                    }
                  </label>
                }
              </fieldset>
              <button
                type="button"
                class="text-xs self-start underline"
                data-testid="mcp-select-all"
                (click)="toggleAll(s)"
              >
                {{ allSelected(s) ? 'Clear all' : 'Select all' }}
              </button>
              @if (selectedPrivate(s); as names) {
                <p style="color: var(--text-muted)" data-testid="mcp-private">
                  Claude will receive your {{ names }} records when it uses them.
                  @if (selected.has('qa')) {
                    Q&amp;A includes deep personal entries.
                  }
                </p>
              }
              <label class="flex items-center gap-2">
                <input type="checkbox" [(ngModel)]="write" />
                Also allow adding and changing items
              </label>
              <div class="flex flex-col gap-1">
                <label class="form-label" for="mcp-expiry">Expires after</label>
                <select id="mcp-expiry" class="input-field" [(ngModel)]="days">
                  <option [ngValue]="30">30 days</option>
                  <option [ngValue]="90">90 days</option>
                  <option [ngValue]="365">1 year</option>
                </select>
              </div>
              <button
                type="button"
                class="btn-primary text-xs self-start"
                [disabled]="busy() || !name.trim() || !selected.size"
                (click)="create()"
              >
                {{ busy() ? 'Creating…' : 'Create key' }}
              </button>
            </div>
          </details>
        }
      }
      @if (error()) {
        <p class="text-xs mt-2" style="color: var(--danger)">{{ error() }}</p>
      }
    </div>
  `,
})
export class McpConfigComponent implements OnInit {
  private readonly integrations = inject(IntegrationsService);

  @Input({ required: true }) displayName = '';
  @Input({ required: true }) description = '';

  readonly status = signal<McpStatus | null>(null);
  readonly created = signal<McpKeyCreated | null>(null);
  readonly busy = signal(false);
  readonly error = signal<string | null>(null);
  readonly selected = new Set<string>(['tasks', 'calendar']);
  name = 'Claude';
  write = false;
  days: McpKeyDays = 90;

  ngOnInit(): void {
    this.load();
  }

  statusLabel(status: McpStatus): string {
    if (!status.enabled) return 'Off';
    const active = status.keys.filter((k) => !this.isExpired(k)).length;
    return active ? `${active} active ${active === 1 ? 'key' : 'keys'}` : 'Not connected';
  }

  domainLabel(name: string): string {
    return DOMAIN_LABELS[name] ?? name;
  }

  selectedPrivate(status: McpStatus): string {
    return status.domains
      .filter((d) => d.private && this.selected.has(d.name))
      .map((d) => this.domainLabel(d.name))
      .join(', ');
  }

  isExpired(key: McpKey): boolean {
    return new Date(key.expires_at).getTime() <= Date.now();
  }

  command(key: McpKeyCreated): string {
    return `claude mcp add --transport http --scope user lifeos ${this.status()?.url} --header "Authorization: Bearer ${key.key}"`;
  }

  toggle(domain: string): void {
    if (!this.selected.delete(domain)) this.selected.add(domain);
  }

  allSelected(status: McpStatus): boolean {
    return status.domains.every((d) => this.selected.has(d.name));
  }

  toggleAll(status: McpStatus): void {
    const clear = this.allSelected(status);
    this.selected.clear();
    if (!clear) status.domains.forEach((d) => this.selected.add(d.name));
  }

  load(): void {
    this.integrations.getMcp().subscribe({
      next: (status) => {
        this.status.set(status);
        this.busy.set(false);
      },
      error: (err) => this.fail(err, 'Failed to load MCP settings'),
    });
  }

  create(): void {
    this.start();
    const body = { name: this.name.trim(), domains: [...this.selected], write: this.write, expires_in_days: this.days };
    this.integrations.createMcpKey(body).subscribe({
      next: (key) => {
        this.created.set(key);
        this.load();
      },
      error: (err) => this.fail(err, 'Failed to create the key'),
    });
  }

  revoke(key: McpKey): void {
    if (!confirm(`Revoke "${key.name}"? Claude loses access immediately.`)) return;
    this.start();
    this.integrations.revokeMcpKey(key.id).subscribe({
      next: () => {
        if (this.created()?.id === key.id) this.created.set(null);
        this.load();
      },
      error: (err) => this.fail(err, 'Failed to revoke the key'),
    });
  }

  private start(): void {
    this.busy.set(true);
    this.error.set(null);
  }

  private fail(err: unknown, fallback: string): void {
    this.error.set(apiErrorMessage(err, fallback));
    this.busy.set(false);
  }
}
