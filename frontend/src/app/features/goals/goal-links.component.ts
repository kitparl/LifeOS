import { Component, Input, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { GoalLinkKind, GoalListItem } from './models/goal.models';
import { GoalsService } from './services/goals.service';

/** "Goals" panel shown on a habit or routine page: linked goals plus a picker to link another. */
@Component({
  selector: 'app-goal-links',
  standalone: true,
  imports: [FormsModule, RouterLink],
  template: `
    <div class="panel !p-0 overflow-hidden">
      <div class="title-bar rounded-none border-x-0 border-t-0">Goals</div>
      <div class="space-y-2 p-3 text-sm">
        @if (linked.length === 0) {
          <p style="color: var(--text-muted)">Not linked to any goal.</p>
        } @else {
          <div class="flex flex-wrap gap-1.5">
            @for (goal of linked; track goal.id) {
              <span class="chip">
                <a [routerLink]="['/goals', goal.id]" class="link">{{ goal.title }}</a>
                <button type="button" class="ml-1" title="Unlink" (click)="unlink(goal)">×</button>
              </span>
            }
          </div>
        }
        @if (candidates.length) {
          <div class="flex gap-2">
            <select class="input-field !w-auto" [(ngModel)]="selectedId">
              <option value="">Link to a goal…</option>
              @for (goal of candidates; track goal.id) {
                <option [value]="goal.id">{{ goal.title }}</option>
              }
            </select>
            <button type="button" class="btn-primary text-xs" [disabled]="!selectedId" (click)="link()">Link</button>
          </div>
        }
      </div>
    </div>
  `,
})
export class GoalLinksComponent implements OnInit {
  private readonly goalsService = inject(GoalsService);

  @Input({ required: true }) kind!: GoalLinkKind;
  @Input({ required: true }) targetId!: string;

  linked: GoalListItem[] = [];
  candidates: GoalListItem[] = [];
  selectedId = '';

  ngOnInit(): void {
    this.load();
  }

  link(): void {
    if (!this.selectedId) return;
    this.goalsService.link(this.selectedId, this.kind, this.targetId).subscribe({
      next: () => {
        this.selectedId = '';
        this.load();
      },
    });
  }

  unlink(goal: GoalListItem): void {
    this.goalsService.unlink(goal.id, this.kind, this.targetId).subscribe({ next: () => this.load() });
  }

  private load(): void {
    const filter = this.kind === 'habits' ? { habitId: this.targetId } : { routineId: this.targetId };
    this.goalsService.list({ ...filter, limit: 100 }).subscribe({
      next: (linked) => {
        this.linked = linked.items;
        this.goalsService.list({ status: 'active', limit: 100 }).subscribe({
          next: (active) => {
            const linkedIds = new Set(this.linked.map((g) => g.id));
            this.candidates = active.items.filter((g) => !linkedIds.has(g.id));
          },
        });
      },
    });
  }
}
