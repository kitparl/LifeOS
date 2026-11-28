import { DatePipe } from '@angular/common';
import { Component, OnInit, inject } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { ActivatedRoute } from '@angular/router';
import { ConfirmService } from '../../shared/confirm/confirm.service';
import { RunReadinessComponent } from '../health/components/run-readiness.component';
import { ActivitySectionsComponent } from './components/activity-sections.component';
import { RunRaceAttachDialogComponent } from './components/run-race-attach-dialog.component';
import { Run, formatDuration, formatPace } from './models/running.models';
import { RunningService } from './services/running.service';

@Component({
  selector: 'app-run-detail',
  standalone: true,
  imports: [RouterLink, DatePipe, ActivitySectionsComponent, RunReadinessComponent, RunRaceAttachDialogComponent],
  template: `
    @if (run; as r) {
      <div class="space-y-3">
        <div class="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h1 class="text-lg font-semibold">{{ r.run_date | date: 'fullDate' }}</h1>
            <p class="text-xs" style="color: var(--text-muted)">{{ r.distance_km }} km · {{ formatDuration(r.duration_seconds) }}</p>
            <div class="flex flex-wrap gap-2 mt-1">
              @if (r.activity_id) {
                <span class="badge badge--default" data-testid="run-detail-synced-badge">Synced from {{ r.origin && r.origin !== 'manual' ? 'Garmin' : 'your watch' }}</span>
              }
              @if (r.race_id) {
                <a [routerLink]="['/running/races', r.race_id]" class="chip no-underline" data-testid="run-detail-race-link">This was a race</a>
              }
            </div>
          </div>
          <div class="flex gap-2">
            @if (r.activity_id && !r.race_id) {
              <button type="button" class="btn-secondary text-xs" data-testid="run-attach-event-button" (click)="attachOpen = true">Attach to event</button>
            }
            <a [routerLink]="['/running', r.id, 'edit']" class="btn-primary text-xs no-underline">Edit</a>
            <button type="button" class="btn-danger text-xs" (click)="remove()">Delete</button>
          </div>
        </div>

        <div class="grid gap-3 md:grid-cols-3">
          <div class="panel text-sm">
            <p class="text-xs" style="color: var(--text-muted)">Distance</p>
            <p class="text-xl font-semibold">{{ r.distance_km }} km</p>
          </div>
          <div class="panel text-sm">
            <p class="text-xs" style="color: var(--text-muted)">Duration</p>
            <p class="text-xl font-semibold">{{ formatDuration(r.duration_seconds) }}</p>
          </div>
          <div class="panel text-sm">
            <p class="text-xs" style="color: var(--text-muted)">Pace</p>
            <p class="text-xl font-semibold">{{ formatPace(r.pace_min_per_km) }}</p>
          </div>
        </div>

        @if (r.weather) {
          <div class="panel text-sm">
            <p class="font-medium mb-1">Weather</p>
            <p class="capitalize" style="color: var(--text)">{{ r.weather }}</p>
          </div>
        }

        @if (r.shoe) {
          <div class="panel text-sm">
            <p class="font-medium mb-1">Shoes</p>
            <p style="color: var(--text)">{{ r.shoe }}</p>
          </div>
        }

        @if (r.notes) {
          <div class="panel text-sm">
            <p class="font-medium mb-1">Notes</p>
            <p class="whitespace-pre-wrap" style="color: var(--text)">{{ r.notes }}</p>
          </div>
        }

        <app-run-readiness [date]="r.run_date" />

        @if (r.activity_id) {
          <app-activity-sections [activityId]="r.activity_id" />
        }

        <a routerLink="/running" class="link text-sm">Back to running</a>

        <app-run-race-attach-dialog [open]="attachOpen" [runId]="r.id" (closed)="attachOpen = false" (attached)="onAttached()" />
      </div>
    } @else if (loading) {
      <p class="text-sm">Loading run…</p>
    } @else {
      <p class="text-sm" style="color: var(--danger)">Run not found.</p>
    }
  `,
})
export class RunDetailComponent implements OnInit {
  private readonly runningService = inject(RunningService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly confirm = inject(ConfirmService);

  readonly formatDuration = formatDuration;
  readonly formatPace = formatPace;

  run: Run | null = null;
  loading = false;
  attachOpen = false;

  ngOnInit(): void {
    const id = this.route.snapshot.paramMap.get('id');
    if (id) this.load(id);
  }

  load(id: string): void {
    this.loading = true;
    this.runningService.getRun(id).subscribe({
      next: (r: Run) => {
        this.run = r;
        this.loading = false;
      },
      error: () => {
        this.run = null;
        this.loading = false;
      },
    });
  }

  onAttached(): void {
    this.attachOpen = false;
    if (this.run) this.load(this.run.id);
  }

  async remove(): Promise<void> {
    if (!this.run) return;
    const ok = await this.confirm.confirm('Delete this run permanently?');
    if (!ok) return;
    this.runningService.deleteRun(this.run.id).subscribe({
      next: () => this.router.navigate(['/running']),
    });
  }
}
