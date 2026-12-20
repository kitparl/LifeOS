import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { map, Observable } from 'rxjs';
import { environment } from '../../../../environments/environment';
import { Page, toPage } from '../../../core/utils/http';
import { Job, JobDocument, JobFilters, JobInput, JobListItem, JobOptions } from '../models/job.models';

function filterParams(filters: JobFilters): HttpParams {
  const set = Object.entries(filters).filter(([, value]) => value) as [string, string][];
  return new HttpParams({ fromObject: Object.fromEntries(set) });
}

@Injectable({ providedIn: 'root' })
export class JobsService {
  private readonly http = inject(HttpClient);
  private readonly api = `${environment.apiUrl}/jobs`;

  list(filters: JobFilters, limit: number, offset: number): Observable<Page<JobListItem>> {
    const params = filterParams(filters).set('limit', limit).set('offset', offset);
    return this.http.get<JobListItem[]>(this.api, { params, observe: 'response' }).pipe(map(toPage));
  }

  options(): Observable<JobOptions> {
    return this.http.get<JobOptions>(`${this.api}/options`);
  }

  get(id: string): Observable<Job> {
    return this.http.get<Job>(`${this.api}/${id}`);
  }

  create(data: JobInput): Observable<Job> {
    return this.http.post<Job>(this.api, data);
  }

  update(id: string, data: JobInput): Observable<Job> {
    return this.http.patch<Job>(`${this.api}/${id}`, data);
  }

  delete(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${id}`);
  }

  exportAll(filters: JobFilters): Observable<Blob> {
    return this.http.get(`${this.api}/export`, { params: filterParams(filters), responseType: 'blob' });
  }

  /** The saved text as a PDF. */
  documentPdf(id: string, document: JobDocument): Observable<Blob> {
    return this.http.get(`${this.api}/${id}/pdf/${document}`, { responseType: 'blob' });
  }

  exportOne(id: string): Observable<Blob> {
    return this.http.get(`${this.api}/${id}/export`, { responseType: 'blob' });
  }
}
