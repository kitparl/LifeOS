import { Component, OnInit, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { apiErrorMessage } from '../../core/utils/http';
import { GoalsService } from './services/goals.service';

@Component({
  selector: 'app-goal-form',
  standalone: true,
  imports: [ReactiveFormsModule, RouterLink],
  template: `
    <div class="max-w-lg">
      <div class="panel !p-0 overflow-hidden">
        <div class="title-bar rounded-none border-x-0 border-t-0">{{ goalId ? 'Edit Goal' : 'New Goal' }}</div>
        <form class="space-y-3 p-4 text-sm" [formGroup]="form" (ngSubmit)="submit()">
          <div>
            <label class="mb-1 block">Title</label>
            <input class="input-field" formControlName="title" />
          </div>
          <div>
            <label class="mb-1 block">Description</label>
            <textarea class="input-field min-h-[80px]" formControlName="description"></textarea>
          </div>
          <div>
            <label class="mb-1 block">Target date (optional)</label>
            <input type="date" class="input-field" formControlName="target_date" />
          </div>
          <div>
            <label class="mb-1 block">Reward for yourself (optional)</label>
            <input class="input-field" formControlName="reward_title" placeholder="e.g. New keyboard" />
          </div>
          <div>
            <label class="mb-1 block">Reward notes (optional)</label>
            <textarea class="input-field min-h-[60px]" formControlName="reward_notes"></textarea>
          </div>
          @if (error) {
            <p class="text-xs" style="color: var(--danger)">{{ error }}</p>
          }
          <div class="flex gap-2">
            <button type="submit" class="btn-primary" [disabled]="form.invalid || saving">
              {{ saving ? 'Saving…' : 'Save' }}
            </button>
            <a routerLink="/goals" class="btn-secondary no-underline">Cancel</a>
          </div>
        </form>
      </div>
    </div>
  `,
})
export class GoalFormComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly goalsService = inject(GoalsService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);

  goalId: string | null = null;
  saving = false;
  error = '';

  form = this.fb.nonNullable.group({
    title: ['', Validators.required],
    description: [''],
    target_date: [''],
    reward_title: [''],
    reward_notes: [''],
  });

  ngOnInit(): void {
    const id = this.route.snapshot.paramMap.get('id');
    if (!id) return;
    this.goalId = id;
    this.goalsService.get(id).subscribe({
      next: (goal) =>
        this.form.patchValue({
          title: goal.title,
          description: goal.description ?? '',
          target_date: goal.target_date ?? '',
          reward_title: goal.reward_title ?? '',
          reward_notes: goal.reward_notes ?? '',
        }),
    });
  }

  submit(): void {
    if (this.form.invalid) return;
    this.saving = true;
    this.error = '';
    const raw = this.form.getRawValue();
    const payload = {
      title: raw.title,
      description: raw.description || null,
      target_date: raw.target_date || null,
      reward_title: raw.reward_title || null,
      reward_notes: raw.reward_notes || null,
    };
    const req = this.goalId
      ? this.goalsService.update(this.goalId, payload)
      : this.goalsService.create(payload);
    req.subscribe({
      next: (goal) => this.router.navigate(['/goals', goal.id]),
      error: (err) => {
        this.error = apiErrorMessage(err, 'Failed to save goal');
        this.saving = false;
      },
    });
  }
}
