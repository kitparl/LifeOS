import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, map, of } from 'rxjs';
import { environment } from '../../../../environments/environment';
import { DownloadToken, FileRecord, FileUsage } from '../models/file.models';
import { Page, toPage } from '../../../core/utils/http';

export type FileListResult = Page<FileRecord>;

@Injectable({ providedIn: 'root' })
export class FilesService {
  private readonly http = inject(HttpClient);
  private readonly api = `${environment.apiUrl}/files`;

  list(opts?: {
    module?: string;
    entityId?: string;
    limit?: number;
    offset?: number;
  }): Observable<FileListResult> {
    let params = new HttpParams();
    if (opts?.module) params = params.set('module', opts.module);
    if (opts?.entityId) params = params.set('entity_id', opts.entityId);
    if (opts?.limit != null) params = params.set('limit', String(opts.limit));
    if (opts?.offset != null) params = params.set('offset', String(opts.offset));
    return this.http.get<FileRecord[]>(this.api, { params, observe: 'response' }).pipe(
      map(toPage),
    );
  }


  get(id: string): Observable<FileRecord> {
    return this.http.get<FileRecord>(`${this.api}/${id}`);
  }

  upload(file: File, module?: string, entityId?: string): Observable<FileRecord> {
    const form = new FormData();
    form.append('file', file);
    if (module) form.append('module', module);
    if (entityId) form.append('entity_id', entityId);
    return this.http.post<FileRecord>(`${this.api}/upload`, form);
  }

  delete(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${id}`);
  }

  downloadToken(id: string): Observable<DownloadToken> {
    return this.http.post<DownloadToken>(`${this.api}/${id}/download-token`, {});
  }

  /** Mint a short-lived token URL suitable for <a href>, <img src>, iframe. */
  tokenUrl(id: string): Observable<string> {
    return this.downloadToken(id).pipe(
      map((t) => {
        const apiRoot = environment.apiUrl.replace(/\/api\/v1$/, '');
        return `${apiRoot}/api/v1/files/${id}/content?token=${encodeURIComponent(t.token)}`;
      }),
    );
  }

  /** File id of a private `/files/{id}/content` URL (any host, with or without a token), else null. */
  fileIdFromUrl(url: string): string | null {
    return url.match(/\/files\/([0-9a-f-]{36})\/content/i)?.[1] ?? null;
  }

  /** An `<img src>`-ready URL: private file URLs get a short-lived token, external URLs pass through. */
  displayUrl(url: string): Observable<string> {
    const id = this.fileIdFromUrl(url);
    return id ? this.tokenUrl(id).pipe(catchError(() => of(url))) : of(url);
  }

  /** Explicit download via authenticated blob request. */
  downloadBlob(id: string): Observable<Blob> {
    return this.http.get(`${this.api}/${id}/content`, { responseType: 'blob' });
  }

  setVisibility(id: string, visibility: 'private' | 'public'): Observable<FileRecord> {
    return this.http.patch<FileRecord>(`${this.api}/${id}`, { visibility });
  }

  usage(): Observable<FileUsage> {
    return this.http.get<FileUsage>(`${this.api}/usage`);
  }

  /** Legacy absolute/relative URL helper (wishlist FileUploadComponent). Prefer tokenUrl for browser opens. */
  contentUrl(record: FileRecord): string {
    if (record.url.startsWith('http')) return record.url;
    const apiRoot = environment.apiUrl.replace(/\/api\/v1$/, '');
    return `${apiRoot}${record.url}`;
  }

  openInNewTab(id: string): void {
    this.tokenUrl(id).subscribe({
      next: (url) => window.open(url, '_blank', 'noopener'),
    });
  }

  saveAsDownload(record: Pick<FileRecord, 'id' | 'filename'>): void {
    this.downloadBlob(record.id).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = record.filename;
        a.click();
        URL.revokeObjectURL(url);
      },
    });
  }
}
