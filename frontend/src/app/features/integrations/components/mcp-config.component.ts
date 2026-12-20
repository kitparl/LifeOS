import { DatePipe } from '@angular/common';
import { Component, Input, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { apiErrorMessage } from '../../../core/utils/http';
import { CopyButtonComponent } from '../../developer/shared/copy-button.component';
import { ChatGPTClientCreated, IntegrationsService, McpKey, McpKeyCreated, McpKeyDays, McpStatus } from '../services/integrations.service';

const DOMAIN_LABELS: Record<string, string> = { dsa: 'DSA', knowledge: 'Knowledge Notes', qa: 'Q&A' };

/** Shared permission controls for Claude keys and ChatGPT OAuth clients. */
@Component({
  selector: 'app-mcp-config',
  standalone: true,
  imports: [DatePipe, FormsModule, CopyButtonComponent],
  host: { class: 'contents' },
  template: `
    <div [id]="prefix" class="panel text-sm">
      <div class="flex items-start justify-between gap-2">
        <div>
          <p class="font-medium">{{ displayName }}</p>
          <p class="text-gray-600 text-xs mt-1">{{ description }}</p>
        </div>
        @if (status(); as s) {
          <span class="text-xs shrink-0" [style.color]="s.enabled && hasActive(s) ? 'var(--success)' : 'var(--text-muted)'">
            {{ statusLabel(s) }}
          </span>
        }
      </div>

      @if (status(); as s) {
        @if (!s.enabled) {
          <p class="text-xs mt-3" style="color: var(--text-muted)" data-testid="mcp-off">
            @if (chatgpt) {
              Built-in OAuth requires <code>MCP_ENABLED=true</code> and a public HTTPS URL.
              If an external MCP issuer is configured, use its OAuth setup.
            } @else {
              Off on this server. Set <code>MCP_ENABLED=true</code> and <code>PUBLIC_BASE_URL</code> in
              <code>backend/.env</code>, then restart LifeOS.
            }
          </p>
        }

        @if (chatgpt && s.enabled && s.url) {
          <div class="mt-3 flex flex-col gap-2 text-xs" data-testid="chatgpt-setup">
            <div>
              <p class="font-medium">Server URL</p>
              <code class="block break-all my-1">{{ s.url }}</code>
              <app-copy-button label="Copy URL" [text]="s.url" />
            </div>
            @if (!registered()) {
              <p>Choose access below and create a client for each ChatGPT account.</p>
            }
            <p>In <a class="underline" href="https://chatgpt.com/plugins" target="_blank" rel="noopener noreferrer">ChatGPT Plugins</a>,
              select + → Add custom MCP server. Name it LifeOS, paste the URL and select <strong>OAuth</strong>.</p>
            @if (registered(); as client) {
              <p style="color: var(--warning)">Copy the secret now. You cannot retrieve it later.</p>
              <p>Open Advanced OAuth settings and choose a predefined client. Use these credentials only there.</p>
              <div>
                <p class="font-medium">Client ID</p>
                <code class="block break-all my-1">{{ client.id }}</code>
                <app-copy-button label="Copy client ID" [text]="client.id" />
              </div>
              <app-copy-button label="Copy client secret" [text]="client.client_secret" />
              <div>
                <p class="font-medium">Default scopes</p>
                <code class="block my-1">lifeos offline_access</code>
                <app-copy-button label="Copy scopes" text="lifeos offline_access" />
              </div>
              <p>Create the plugin, sign in to this LifeOS account and review the permissions.</p>
              <button type="button" class="btn-primary self-start" (click)="registered.set(null); load()">Done</button>
            }
          </div>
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
                      @if (chatgpt) {
                        · {{ k.authorized ? 'Authorized' : 'Awaiting authorization' }}
                      }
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

        @if (s.enabled && !created() && !registered()) {
          <details class="mt-3 text-xs" [open]="!s.keys.length">
            <summary class="cursor-pointer font-medium">{{ chatgpt ? 'New OAuth client' : 'New key' }}</summary>
            <div class="mt-3 flex flex-col gap-2">
              <div class="flex flex-col gap-1">
                <label class="form-label" for="{{ prefix }}-name">Name</label>
                <input id="{{ prefix }}-name" class="input-field" maxlength="60" autocomplete="off" [(ngModel)]="name" />
              </div>
              @if (chatgpt) {
                <div class="flex flex-col gap-1">
                  <label class="form-label" for="chatgpt-callback">ChatGPT callback URL</label>
                  <input id="chatgpt-callback" class="input-field" type="url" maxlength="256"
                    autocomplete="off" [(ngModel)]="callback" />
                  <p style="color: var(--text-muted)">Copy the exact Callback URL from Advanced OAuth settings.
                    Leave blank only for the standard connector_platform_oauth_redirect callback.</p>
                </div>
              }
              <fieldset class="flex flex-wrap gap-3">
                <legend class="form-label">{{ clientName }} can see</legend>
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
                  {{ clientName }} will receive your {{ names }} records when it uses them.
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
                <label class="form-label" for="{{ prefix }}-expiry">Expires after</label>
                <select id="{{ prefix }}-expiry" class="input-field" [(ngModel)]="days">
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
                {{ busy() ? 'Creating…' : chatgpt ? 'Create OAuth client' : 'Create key' }}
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

  @Input() chatgpt = false;
  readonly registered = signal<ChatGPTClientCreated | null>(null);

  get clientName(): string {
    return this.chatgpt ? 'ChatGPT' : 'Claude';
  }

  get prefix(): string {
    return this.chatgpt ? 'chatgpt-mcp' : 'mcp';
  }

  readonly status = signal<McpStatus | null>(null);
  readonly created = signal<McpKeyCreated | null>(null);
  readonly busy = signal(false);
  readonly error = signal<string | null>(null);
  readonly selected = new Set<string>(['tasks', 'calendar']);
  name = 'Claude';
  callback = '';
  write = false;
  days: McpKeyDays = 90;

  ngOnInit(): void {
    this.name = this.clientName;
    if (this.chatgpt) this.selected.clear();
    this.load();
  }

  hasActive(status: McpStatus): boolean {
    return status.keys.some((k) => !this.isExpired(k) && (!this.chatgpt || k.authorized));
  }

  statusLabel(status: McpStatus): string {
    if (!status.enabled) return 'Off';
    if (this.chatgpt) return this.hasActive(status) ? 'Authorized' : 'Not connected';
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
    const request = this.chatgpt ? this.integrations.getChatGPTMcp() : this.integrations.getMcp();
    request.subscribe({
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
    if (this.chatgpt) {
      const redirect = this.callback.trim();
      this.integrations.createChatGPTClient(redirect ? { ...body, redirect_uri: redirect } : body).subscribe({
        next: (client) => {
          this.registered.set(client);
          this.callback = '';
          this.selected.clear();
          this.write = false;
          this.name = this.clientName;
          this.days = 90;
          this.load();
        },
        error: (err) => this.fail(err, 'Failed to register ChatGPT'),
      });
      return;
    }
    this.integrations.createMcpKey(body).subscribe({
      next: (key) => {
        this.created.set(key);
        this.load();
      },
      error: (err) => this.fail(err, 'Failed to create the key'),
    });
  }

  revoke(key: McpKey): void {
    if (!confirm(`Revoke "${key.name}"? ${this.clientName} loses access immediately.`)) return;
    this.start();
    const request = this.chatgpt ? this.integrations.revokeChatGPTClient(key.id) : this.integrations.revokeMcpKey(key.id);
    request.subscribe({
      next: () => {
        if (this.registered()?.id === key.id) this.registered.set(null);
        if (this.created()?.id === key.id) this.created.set(null);
        this.load();
      },
      error: (err) => this.fail(err, this.chatgpt ? 'Failed to revoke ChatGPT access' : 'Failed to revoke the key'),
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
