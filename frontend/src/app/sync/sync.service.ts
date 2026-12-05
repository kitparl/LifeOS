import { HttpClient, HttpErrorResponse, HttpHeaders, HttpResponse } from '@angular/common/http';
import { Injectable, computed, effect, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../environments/environment';
import { AuthService } from '../core/services/auth.service';
import { lifeosDb } from './lifeos-db';
import { EntityCacheRecord, SyncOperationRecord, SyncStatus } from './sync.models';

const CACHE_AGE_MS = 24 * 60 * 60 * 1000;
const CACHEABLE_MODULES = new Set(['tasks', 'habits', 'calendar', 'routines', 'preferences', 'timeline']);
const MAX_RETRIES = 15;
/** Client errors that replay will not fix by retrying. */
const NON_RETRYABLE_STATUSES = new Set([400, 404, 405, 409, 422]);

@Injectable({ providedIn: 'root' })
export class SyncService {
  private readonly http = inject(HttpClient);
  readonly accountId = computed(() => this.auth.user()?.id ?? null);
  private readonly auth = inject(AuthService);

  readonly online = signal(typeof navigator !== 'undefined' ? navigator.onLine : true);
  readonly syncing = signal(false);
  readonly pendingCount = signal(0);
  readonly lastFlushError = signal<string | null>(null);
  readonly pendingSummary = signal<string | null>(null);

  readonly status = computed<SyncStatus>(() => {
    if (!this.online()) return 'offline';
    if (this.lastFlushError()) return 'error';
    if (this.syncing() || this.pendingCount() > 0) return 'syncing';
    return 'synced';
  });

  readonly statusDetail = computed(() => {
    const pending = this.pendingCount();
    if (pending <= 0) {
      return this.lastFlushError();
    }
    const summary = this.pendingSummary();
    const err = this.lastFlushError();
    if (summary && err) return `${summary} — ${err}`;
    return summary ?? err;
  });

  private initialized = false;
  private readonly writeLocks = new Map<string, Promise<unknown>>();

  constructor() {
    effect(() => {
      const accountId = this.accountId();
      this.lastFlushError.set(null);
      this.pendingCount.set(0);
      this.pendingSummary.set(null);
      void this.refreshPendingCount(accountId);
    });
  }

  async init(): Promise<void> {
    if (this.initialized || typeof window === 'undefined') return;
    this.initialized = true;
    await this.refreshPendingCount();

    window.addEventListener('online', () => {
      this.online.set(true);
      void this.flush();
    });
    window.addEventListener('offline', () => this.online.set(false));

    setInterval(() => {
      if (this.online()) void this.flush();
    }, 30_000);

    if (this.online()) void this.flush();
  }

  isOnline(): boolean {
    return this.online();
  }

  canCache(url: string): boolean {
    const path = this.apiPath(url);
    return path !== null && CACHEABLE_MODULES.has(path.split('/')[0]);
  }

  canQueue(method: string, url: string, body: unknown): body is { value: unknown } {
    // Preferences are complete replacements. Replaying them after a lost response
    // preserves the same value, even if the first request already committed.
    return method === 'PUT' && /^preferences\/[a-z0-9_.-]+$/i.test(this.apiPath(url) ?? '')
      && typeof body === 'object' && body !== null && 'value' in body;
  }

  private apiPath(url: string): string | null {
    const prefix = environment.apiUrl + '/';
    return url.startsWith(prefix) ? url.slice(prefix.length).split('?')[0] : null;
  }

  async cacheResponse(accountId: string, url: string, response: HttpResponse<unknown>): Promise<void> {
    const key = JSON.stringify([accountId, url]);
    await lifeosDb.entityCache.put({
      key,
      data: response.body,
      fetchedAt: Date.now(),
      totalCount: response.headers.get('X-Total-Count') ?? undefined,
      totalAmount: response.headers.get('X-Total-Amount') ?? undefined,
    });
  }

  async getCached(accountId: string, url: string): Promise<EntityCacheRecord | null> {
    const key = JSON.stringify([accountId, url]);
    const row = await lifeosDb.entityCache.get(key);
    return row && Date.now() - row.fetchedAt <= CACHE_AGE_MS ? row : null;
  }

  private operationId(accountId: string, url: string): string {
    return JSON.stringify([accountId, url]);
  }

  private async serializeWrite<T>(id: string, work: () => Promise<T>): Promise<T> {
    if (typeof navigator !== 'undefined' && navigator.locks) {
      return navigator.locks.request(`lifeos.preference.${id}`, work);
    }
    const previous = this.writeLocks.get(id);
    const pending = previous ? previous.catch(() => undefined).then(work) : work();
    this.writeLocks.set(id, pending);
    try {
      return await pending;
    } finally {
      if (this.writeLocks.get(id) === pending) this.writeLocks.delete(id);
    }
  }

  async writePreference(
    accountId: string, url: string, send: () => Promise<HttpResponse<unknown>>,
  ): Promise<HttpResponse<unknown>> {
    const id = this.operationId(accountId, url);
    return this.serializeWrite(id, async () => {
      if (accountId !== this.accountId()) throw new HttpErrorResponse({ status: 401, url });
      const response = await send();
      // A newer successful write replaces any queued value for this same key.
      await lifeosDb.syncOperations.delete(id).catch(() => undefined);
      if (accountId === this.accountId()) this.lastFlushError.set(null);
      await this.refreshPendingCount(accountId).catch(() => undefined);
      return response;
    });
  }

  async enqueue(accountId: string, url: string, body: unknown): Promise<void> {
    const op: SyncOperationRecord = {
      id: this.operationId(accountId, url),
      accountId,
      method: 'PUT',
      url,
      body: JSON.stringify(body),
      createdAt: Date.now(),
      retries: 0,
    };
    await this.serializeWrite(op.id, () => lifeosDb.syncOperations.put(op));
    await this.refreshPendingCount(accountId);
  }

  private async operations(accountId: string | null): Promise<SyncOperationRecord[]> {
    return accountId === null ? [] : lifeosDb.syncOperations.where('accountId').equals(accountId).sortBy('createdAt');
  }

  private async removeIfCurrent(op: SyncOperationRecord): Promise<void> {
    await lifeosDb.syncOperations.where('id').equals(op.id)
      .filter((current) => current.createdAt === op.createdAt && current.body === op.body).delete();
  }

  async refreshPendingCount(accountId = this.accountId()): Promise<void> {
    const ops = await this.operations(accountId);
    if (accountId !== this.accountId()) return;
    this.pendingCount.set(ops.length);
    this.pendingSummary.set(ops.length > 0 ? this.describeOp(ops[0]) : null);
  }

  async flush(): Promise<void> {
    if (this.syncing() || !this.online()) return;
    const accountId = this.accountId();
    if (!accountId) return;
    this.syncing.set(true);
    try {
      for (const op of await this.operations(accountId)) {
        if (accountId !== this.accountId()) return;
        await this.serializeWrite(op.id, async () => {
          const current = await lifeosDb.syncOperations.get(op.id);
          if (accountId !== this.accountId() || !current) return;
          try {
            const body = current.body ? JSON.parse(current.body) : undefined;
            await firstValueFrom(this.http.request(current.method, current.url, {
              body,
              headers: new HttpHeaders({ 'X-Sync-Replay': '1' }),
              observe: 'response',
            }));
            await this.removeIfCurrent(current);
            if (accountId === this.accountId()) this.lastFlushError.set(null);
          } catch (err) {
            if (accountId !== this.accountId()) return;
            this.lastFlushError.set(this.formatFlushError(current, err));
            if (this.shouldDropOperation(current, err)) {
              await this.removeIfCurrent(current);
            } else {
              await lifeosDb.syncOperations.update(current.id, { retries: current.retries + 1 });
            }
          }
        });
        if (this.lastFlushError()) break;
      }
    } finally {
      this.syncing.set(false);
      await this.refreshPendingCount();
    }
  }

  private shouldDropOperation(op: SyncOperationRecord, err: unknown): boolean {
    if (err instanceof HttpErrorResponse && NON_RETRYABLE_STATUSES.has(err.status)) {
      return true;
    }
    return op.retries + 1 >= MAX_RETRIES;
  }

  private describeOp(op: SyncOperationRecord): string {
    const path = op.url.replace(/^https?:\/\/[^/]+/, '');
    return `${op.method} ${path}`;
  }

  private formatFlushError(op: SyncOperationRecord, err: unknown): string {
    const action = this.describeOp(op);
    if (err instanceof HttpErrorResponse) {
      const detail =
        typeof err.error === 'object' && err.error && 'detail' in err.error
          ? String((err.error as { detail: unknown }).detail)
          : err.statusText || 'Request failed';
      return `${action} failed (${err.status || 0}): ${detail}`;
    }
    if (err instanceof Error) {
      return `${action} failed: ${err.message}`;
    }
    return `${action} failed`;
  }
}
