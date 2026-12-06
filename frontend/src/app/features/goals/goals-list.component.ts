import { Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ListPaginatorComponent } from '../../shared/pagination/list-paginator.component';
import { GoalListItem, GoalStatus } from './models/goal.models';
import { GoalsService } from './services/goals.service';

@Component({
  selector: 'app-goals-list',
  standalone: true,
  imports: [FormsModule, RouterLink, ListPaginatorComponent],
  template: `
    <div class="space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2 text-sm">
        <label class="flex items-center gap-2 text-xs">
          Status
          <select class="input-field !w-auto" [ngModel]="status" (ngModelChange)="setStatus($event)">
            <option value="active">Active</option>
            <option value="completed">Completed</option>
            <option value="archived">Archived</option>
          </select>
        </label>
        <a routerLink="/goals/new" class="btn-primary text-xs no-underline">New Goal</a>
      </div>

      @if (loading) {
        <p class="text-sm" style="color: var(--text-muted)">Loading goals…</p>
      } @else if (total === 0) {
        <div class="panel">
          <p class="text-sm" style="color: var(--text-muted)">No {{ status }} goals.</p>
          <a routerLink="/goals/new" class="btn-primary mt-2 inline-block text-xs no-underline">Create goal</a>
        </div>
      } @else {
        <div class="space-y-2">
          @for (goal of goals; track goal.id) {
            <article class="panel space-y-2">
              <div class="flex flex-wrap items-start justify-between gap-2">
                <a [routerLink]="['/goals', goal.id]" class="link font-medium">{{ goal.title }}</a>
                <span class="text-xs" style="color: var(--text-muted)">
                  {{ goal.progress.done }}/{{ goal.progress.total }} done
                  @if (goal.target_date) { · by {{ goal.target_date }} }
                </span>
              </div>
              <progress class="h-2 w-full" [value]="goal.progress.done" [max]="goal.progress.total || 1"></progress>
              @if (goal.reward_title) {
                <p class="text-xs" style="color: var(--text-muted)">
                  Reward: {{ goal.reward_title }}{{ goal.reward_claimed_at ? ' (claimed)' : '' }}
                </p>
              }
            </article>
          }
        </div>
        <app-list-paginator
          [total]="total"
          [pageSize]="pageSize"
          [currentPage]="currentPage"
          (pageChange)="setPage($event)"
        />
      }
    </div>
  `,
})
export class GoalsListComponent implements OnInit {
  private readonly goalsService = inject(GoalsService);

  goals: GoalListItem[] = [];
  status: GoalStatus = 'active';
  total = 0;
  loading = false;
  currentPage = 1;
  readonly pageSize = 25;

  ngOnInit(): void {
    this.load();
  }

  setStatus(status: GoalStatus): void {
    this.status = status;
    this.currentPage = 1;
    this.load();
  }

  setPage(page: number): void {
    this.currentPage = page;
    this.load();
  }

  private load(): void {
    this.loading = true;
    this.goalsService
      .list({ status: this.status, limit: this.pageSize, offset: (this.currentPage - 1) * this.pageSize })
      .subscribe({
        next: (result) => {
          this.goals = result.items;
          this.total = result.total;
          this.loading = false;
        },
        error: () => (this.loading = false),
      });
  }
}
