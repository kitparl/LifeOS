import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { map, Observable } from 'rxjs';
import { environment } from '../../../../environments/environment';
import { Page, toPage } from '../../../core/utils/http';
import {
  Goal,
  GoalCreate,
  GoalItemCreate,
  GoalItemUpdate,
  GoalLinkKind,
  GoalListItem,
  GoalStatus,
  GoalUpdate,
} from '../models/goal.models';

export interface GoalListQuery {
  status?: GoalStatus;
  habitId?: string;
  routineId?: string;
  limit?: number;
  offset?: number;
}

@Injectable({ providedIn: 'root' })
export class GoalsService {
  private readonly http = inject(HttpClient);
  private readonly api = `${environment.apiUrl}/goals`;

  list(query: GoalListQuery = {}): Observable<Page<GoalListItem>> {
    let params = new HttpParams();
    if (query.status) params = params.set('status', query.status);
    if (query.habitId) params = params.set('habit_id', query.habitId);
    if (query.routineId) params = params.set('routine_id', query.routineId);
    if (query.limit != null) params = params.set('limit', String(query.limit));
    if (query.offset != null) params = params.set('offset', String(query.offset));
    return this.http.get<GoalListItem[]>(this.api, { params, observe: 'response' }).pipe(map(toPage));
  }

  get(id: string): Observable<Goal> {
    return this.http.get<Goal>(`${this.api}/${id}`);
  }

  create(data: GoalCreate): Observable<Goal> {
    return this.http.post<Goal>(this.api, data);
  }

  update(id: string, data: GoalUpdate): Observable<Goal> {
    return this.http.patch<Goal>(`${this.api}/${id}`, data);
  }

  delete(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${id}`);
  }

  addItem(goalId: string, data: GoalItemCreate): Observable<Goal> {
    return this.http.post<Goal>(`${this.api}/${goalId}/items`, data);
  }

  updateItem(goalId: string, itemId: string, data: GoalItemUpdate): Observable<Goal> {
    return this.http.patch<Goal>(`${this.api}/${goalId}/items/${itemId}`, data);
  }

  deleteItem(goalId: string, itemId: string): Observable<Goal> {
    return this.http.delete<Goal>(`${this.api}/${goalId}/items/${itemId}`);
  }

  reorderItems(goalId: string, itemIds: string[]): Observable<Goal> {
    return this.http.post<Goal>(`${this.api}/${goalId}/items/reorder`, { item_ids: itemIds });
  }

  link(goalId: string, kind: GoalLinkKind, targetId: string): Observable<Goal> {
    return this.http.put<Goal>(`${this.api}/${goalId}/${kind}/${targetId}`, {});
  }

  unlink(goalId: string, kind: GoalLinkKind, targetId: string): Observable<Goal> {
    return this.http.delete<Goal>(`${this.api}/${goalId}/${kind}/${targetId}`);
  }
}
