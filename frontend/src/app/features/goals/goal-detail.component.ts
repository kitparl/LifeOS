import { DatePipe } from '@angular/common';
import { Component, OnInit, inject } from '@angular/core';
import { FormBuilder, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { ConfirmService } from '../../shared/confirm/confirm.service';
import { HabitsService } from '../habits/services/habits.service';
import { RoutinesService } from '../routines/services/routines.service';
import { Goal, GoalItem, GoalLinkKind, GoalStatus, LinkedBrief } from './models/goal.models';
import { GoalsService } from './services/goals.service';

@Component({
  selector: 'app-goal-detail',
  standalone: true,
  imports: [DatePipe, FormsModule, ReactiveFormsModule, RouterLink],
  template: `
    @if (goal; as g) {
      <div class="space-y-3">
        <div class="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h1 class="text-lg font-semibold">{{ g.title }}</h1>
            <p class="text-xs capitalize" style="color: var(--text-muted)">
              {{ g.status }}
              @if (g.target_date) { · target {{ g.target_date | date: 'mediumDate' }} }
            </p>
          </div>
          <div class="flex flex-wrap gap-2">
            @if (g.status === 'active') {
              <button type="button" class="btn-primary text-xs" (click)="setStatus('completed')">Complete goal</button>
              <button type="button" class="btn-ghost text-xs" (click)="setStatus('archived')">Archive</button>
            } @else {
              <button type="button" class="btn-ghost text-xs" (click)="setStatus('active')">Reopen</button>
            }
            <a [routerLink]="['/goals', g.id, 'edit']" class="btn-primary text-xs no-underline">Edit</a>
            <button type="button" class="input-field !w-auto text-xs text-red-700" (click)="remove()">Delete</button>
          </div>
        </div>

        @if (g.description) {
          <div class="panel text-sm">
            <p class="whitespace-pre-wrap">{{ g.description }}</p>
          </div>
        }

        @if (g.status === 'active' && g.progress.total > 0 && g.progress.done === g.progress.total) {
          <div class="panel flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>Every item is done. Mark the goal complete?</span>
            <button type="button" class="btn-primary text-xs" (click)="setStatus('completed')">Complete goal</button>
          </div>
        }

        @if (g.reward_title) {
          <div class="panel flex flex-wrap items-center justify-between gap-2 text-sm">
            <div>
              <p class="text-xs" style="color: var(--text-muted)">Reward</p>
              <p class="font-medium">{{ g.reward_title }}</p>
              @if (g.reward_notes) {
                <p class="whitespace-pre-wrap text-xs" style="color: var(--text-muted)">{{ g.reward_notes }}</p>
              }
            </div>
            @if (g.reward_claimed_at) {
              <button type="button" class="btn-ghost text-xs" (click)="claimGoalReward(false)">
                Claimed {{ g.reward_claimed_at | date: 'mediumDate' }} · Undo
              </button>
            } @else if (g.status === 'completed') {
              <button type="button" class="btn-primary text-xs" (click)="claimGoalReward(true)">Claim reward</button>
            } @else {
              <span class="text-xs" style="color: var(--text-muted)">Complete the goal to claim</span>
            }
          </div>
        }

        <div class="panel !p-0 overflow-hidden">
          <div class="title-bar rounded-none border-x-0 border-t-0">
            Contents ({{ g.progress.done }}/{{ g.progress.total }})
          </div>
          <div class="p-3">
            <progress class="mb-3 h-2 w-full" [value]="g.progress.done" [max]="g.progress.total || 1"></progress>
            @if (g.items.length === 0) {
              <p class="text-sm" style="color: var(--text-muted)">No items yet. Add the first entry below.</p>
            } @else {
              <ol class="divide-y divide-[var(--xp-border)] text-sm">
                @for (item of g.items; track item.id; let i = $index; let last = $last) {
                  <li class="flex items-start gap-2 py-2">
                    <input
                      type="checkbox"
                      class="mt-1"
                      [checked]="item.is_done"
                      (change)="toggleItem(item, $event)"
                    />
                    <div class="min-w-0 flex-1">
                      <p [class.line-through]="item.is_done">{{ i + 1 }}. {{ item.title }}</p>
                      @if (item.notes) {
                        <p class="text-xs" style="color: var(--text-muted)">{{ item.notes }}</p>
                      }
                      @if (item.reward_title) {
                        <p class="text-xs" style="color: var(--text-muted)">
                          Reward: {{ item.reward_title }}
                          @if (item.reward_claimed_at) {
                            · claimed
                            <button type="button" class="underline" (click)="claimItemReward(item, false)">undo</button>
                          } @else if (item.is_done) {
                            ·
                            <button type="button" class="underline" (click)="claimItemReward(item, true)">claim</button>
                          }
                        </p>
                      }
                    </div>
                    <div class="flex gap-2 text-xs">
                      <button type="button" class="underline" [disabled]="i === 0" (click)="move(i, -1)">↑</button>
                      <button type="button" class="underline" [disabled]="last" (click)="move(i, 1)">↓</button>
                      <button type="button" class="underline" style="color: var(--danger)" (click)="removeItem(item)">Delete</button>
                    </div>
                  </li>
                }
              </ol>
            }

            <form class="mt-3 flex flex-wrap gap-2 text-sm" [formGroup]="itemForm" (ngSubmit)="addItem()">
              <input class="input-field !w-auto min-w-[12rem] flex-1" formControlName="title" placeholder="New item" />
              <input class="input-field !w-auto min-w-[10rem]" formControlName="reward_title" placeholder="Reward (optional)" />
              <button type="submit" class="btn-primary text-xs" [disabled]="itemForm.invalid">Add</button>
            </form>
          </div>
        </div>

        <div class="panel !p-0 overflow-hidden">
          <div class="title-bar rounded-none border-x-0 border-t-0">Linked habits and routines</div>
          <div class="space-y-2 p-3 text-sm">
            <div class="flex flex-wrap gap-1.5">
              @for (h of g.habits; track h.id) {
                <span class="chip">
                  <a [routerLink]="['/habits', h.id]" class="link">Habit: {{ h.name }}</a>
                  <button type="button" class="ml-1" title="Unlink" (click)="unlink('habits', h.id)">×</button>
                </span>
              }
              @for (r of g.routines; track r.id) {
                <span class="chip">
                  <a [routerLink]="['/routines', r.id]" class="link">Routine: {{ r.name }}</a>
                  <button type="button" class="ml-1" title="Unlink" (click)="unlink('routines', r.id)">×</button>
                </span>
              }
              @if (!g.habits.length && !g.routines.length) {
                <p style="color: var(--text-muted)">Nothing linked yet.</p>
              }
            </div>
            <div class="flex flex-wrap gap-2">
              @if (habitOptions().length) {
                <select class="input-field !w-auto" [ngModel]="''" (ngModelChange)="link('habits', $event)">
                  <option value="">Link a habit…</option>
                  @for (h of habitOptions(); track h.id) {
                    <option [value]="h.id">{{ h.name }}</option>
                  }
                </select>
              }
              @if (routineOptions().length) {
                <select class="input-field !w-auto" [ngModel]="''" (ngModelChange)="link('routines', $event)">
                  <option value="">Link a routine…</option>
                  @for (r of routineOptions(); track r.id) {
                    <option [value]="r.id">{{ r.name }}</option>
                  }
                </select>
              }
            </div>
          </div>
        </div>

        <a routerLink="/goals" class="text-sm underline" style="color: var(--xp-blue)">Back to goals</a>
      </div>
    } @else if (loading) {
      <p class="text-sm">Loading goal…</p>
    } @else {
      <p class="text-sm text-red-700">Goal not found.</p>
    }
  `,
})
export class GoalDetailComponent implements OnInit {
  private readonly goalsService = inject(GoalsService);
  private readonly habitsService = inject(HabitsService);
  private readonly routinesService = inject(RoutinesService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly confirm = inject(ConfirmService);
  private readonly fb = inject(FormBuilder);

  goal: Goal | null = null;
  loading = false;
  private allHabits: LinkedBrief[] = [];
  private allRoutines: LinkedBrief[] = [];

  itemForm = this.fb.nonNullable.group({
    title: ['', Validators.required],
    reward_title: [''],
  });

  ngOnInit(): void {
    const id = this.route.snapshot.paramMap.get('id');
    if (!id) return;
    this.loading = true;
    this.goalsService.get(id).subscribe({
      next: (goal) => {
        this.goal = goal;
        this.loading = false;
      },
      error: () => (this.loading = false),
    });
    this.habitsService.list({ limit: 100 }).subscribe({
      next: (page) => (this.allHabits = page.items.map((h) => ({ id: h.id, name: h.name }))),
    });
    this.routinesService.list({ limit: 100 }).subscribe({
      next: (page) => (this.allRoutines = page.items.map((r) => ({ id: r.id, name: r.name }))),
    });
  }

  habitOptions(): LinkedBrief[] {
    const linked = new Set(this.goal?.habits.map((h) => h.id));
    return this.allHabits.filter((h) => !linked.has(h.id));
  }

  routineOptions(): LinkedBrief[] {
    const linked = new Set(this.goal?.routines.map((r) => r.id));
    return this.allRoutines.filter((r) => !linked.has(r.id));
  }

  private apply = { next: (goal: Goal) => (this.goal = goal) };

  setStatus(status: GoalStatus): void {
    if (!this.goal) return;
    this.goalsService.update(this.goal.id, { status }).subscribe(this.apply);
  }

  claimGoalReward(claimed: boolean): void {
    if (!this.goal) return;
    this.goalsService.update(this.goal.id, { reward_claimed: claimed }).subscribe(this.apply);
  }

  addItem(): void {
    if (!this.goal || this.itemForm.invalid) return;
    const raw = this.itemForm.getRawValue();
    this.goalsService
      .addItem(this.goal.id, { title: raw.title, reward_title: raw.reward_title || null })
      .subscribe({
        next: (goal) => {
          this.goal = goal;
          this.itemForm.reset({ title: '', reward_title: '' });
        },
      });
  }

  toggleItem(item: GoalItem, event: Event): void {
    if (!this.goal) return;
    const is_done = (event.target as HTMLInputElement).checked;
    this.goalsService.updateItem(this.goal.id, item.id, { is_done }).subscribe(this.apply);
  }

  claimItemReward(item: GoalItem, claimed: boolean): void {
    if (!this.goal) return;
    this.goalsService.updateItem(this.goal.id, item.id, { reward_claimed: claimed }).subscribe(this.apply);
  }

  removeItem(item: GoalItem): void {
    if (!this.goal) return;
    this.goalsService.deleteItem(this.goal.id, item.id).subscribe(this.apply);
  }

  move(index: number, delta: number): void {
    if (!this.goal) return;
    const ids = this.goal.items.map((i) => i.id);
    const target = index + delta;
    if (target < 0 || target >= ids.length) return;
    [ids[index], ids[target]] = [ids[target], ids[index]];
    this.goalsService.reorderItems(this.goal.id, ids).subscribe(this.apply);
  }

  link(kind: GoalLinkKind, targetId: string): void {
    if (!this.goal || !targetId) return;
    this.goalsService.link(this.goal.id, kind, targetId).subscribe(this.apply);
  }

  unlink(kind: GoalLinkKind, targetId: string): void {
    if (!this.goal) return;
    this.goalsService.unlink(this.goal.id, kind, targetId).subscribe(this.apply);
  }

  async remove(): Promise<void> {
    if (!this.goal) return;
    const ok = await this.confirm.confirm('Delete this goal permanently? Linked habits and routines are kept.');
    if (!ok) return;
    this.goalsService.delete(this.goal.id).subscribe({ next: () => this.router.navigate(['/goals']) });
  }
}
