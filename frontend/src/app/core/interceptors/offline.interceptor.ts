import { HttpErrorResponse, HttpHeaders, HttpInterceptorFn, HttpResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { filter, firstValueFrom, from, map, tap } from 'rxjs';
import { SyncService } from '../../sync/sync.service';
import { SKIP_LIFEOS_AUTH } from '../utils/http';

export const offlineInterceptor: HttpInterceptorFn = (req, next) => {
  if (req.headers.has('X-Sync-Replay') || req.context.get(SKIP_LIFEOS_AUTH)) return next(req);
  const sync = inject(SyncService);
  const accountId = sync.accountId();
  if (!accountId) return next(req);

  if (req.method === 'GET' && req.responseType === 'json' && sync.canCache(req.url)) {
    if (!sync.isOnline()) {
      return from(sync.getCached(accountId, req.urlWithParams)).pipe(map((cached) => {
        if (!cached || sync.accountId() !== accountId) {
          throw new HttpErrorResponse({ status: 0, statusText: 'Offline', url: req.url });
        }
        let headers = new HttpHeaders();
        if (cached.totalCount !== undefined) headers = headers.set('X-Total-Count', cached.totalCount);
        if (cached.totalAmount !== undefined) headers = headers.set('X-Total-Amount', cached.totalAmount);
        return new HttpResponse({ body: cached.data, headers });
      }));
    }
    return next(req).pipe(tap((event) => {
      if (event instanceof HttpResponse && event.body != null && sync.accountId() === accountId) {
        void sync.cacheResponse(accountId, req.urlWithParams, event).catch(() => undefined);
      }
    }));
  }

  const body = req.body;
  if (sync.canQueue(req.method, req.urlWithParams, body)) {
    if (sync.isOnline()) {
      return from(sync.writePreference(accountId, req.urlWithParams, () => firstValueFrom(
        next(req).pipe(filter((event): event is HttpResponse<unknown> => event instanceof HttpResponse)),
      )));
    }
    return from(sync.enqueue(accountId, req.urlWithParams, body)).pipe(map(() => new HttpResponse({
      status: 202,
      body: { value: body.value, key: req.url.split('/').at(-1), updated_at: null },
    })));
  }

  return next(req);
};
