import { DatePipe } from '@angular/common';
import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges, inject, signal } from '@angular/core';
import { apiErrorMessage } from '../../../core/utils/http';
import { ModalComponent } from '../../../shared/modal/modal.component';
import { RaceEvent } from '../models/running.models';
import { RunningService } from '../services/running.service';

/** Pick the event this synced run belongs to; the server lists free events within three days, closest first. */
@Component({
  selector: 'app-run-race-attach-dialog',
  standalone: true,
  imports: [ModalComponent, DatePipe],
  template: `
    <app-modal [open]="open" title="Attach to event" [maxWidth]="'560px'" [hasFooter]="false" (closed)="closed.emit()">
      <div body class="space-y-3 text-sm">
        @if (loading()) {
          <div class="skeleton" style="width: 200px; height: 14px"></div>
        } @else if (!candidates().length) {
          <p style="color: var(--text-muted)" data-testid="run-attach-empty">
            No events within 3 days of this run. Add the event in Events first.
          </p>
        } @else {
          <p style="color: var(--text-muted)">
            Choose the event this run was. Its finish time will be set from this run; bib, position and medal stay as
            you entered them.
          </p>
          <ul class="space-y-2">
            @for (race of candidates(); track race.id) {
              <li class="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--xp-border)] p-2">
                <span>
                  <span class="font-medium">{{ race.name }}</span>
                  <span style="color: var(--text-muted)"> · {{ race.race_date | date: 'mediumDate' }}</span>
                </span>
                <button
                  type="button"
                  class="btn-primary text-xs"
                  [attr.data-testid]="'run-attach-choose-' + race.id"
                  [disabled]="busy()"
                  (click)="attach(race)"
                >Attach</button>
              </li>
            }
          </ul>
        }
        @if (error()) {
          <p class="text-xs" style="color: var(--danger)">{{ error() }}</p>
        }
        <div class="flex justify-end">
          <button type="button" class="btn-secondary text-xs" (click)="closed.emit()">Cancel</button>
        </div>
      </div>
    </app-modal>
  `,
})
export class RunRaceAttachDialogComponent implements OnChanges {
  private readonly running = inject(RunningService);

  @Input() open = false;
  @Input({ required: true }) runId = '';
  @Output() readonly closed = new EventEmitter<void>();
  @Output() readonly attached = new EventEmitter<RaceEvent>();

  readonly candidates = signal<RaceEvent[]>([]);
  readonly loading = signal(false);
  readonly busy = signal(false);
  readonly error = signal('');

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['open']?.currentValue === true && this.runId) this.load();
  }

  attach(race: RaceEvent): void {
    this.busy.set(true);
    this.error.set('');
    this.running.attachRun(race.id, this.runId).subscribe({
      next: (attached) => {
        this.busy.set(false);
        this.attached.emit(attached);
      },
      error: (err) => {
        this.error.set(apiErrorMessage(err, 'The run could not be attached'));
        this.busy.set(false);
      },
    });
  }

  private load(): void {
    this.loading.set(true);
    this.error.set('');
    this.candidates.set([]);
    this.running.listRunRaceCandidates(this.runId).subscribe({
      next: (races) => {
        this.candidates.set(races);
        this.loading.set(false);
      },
      error: (err) => {
        this.error.set(apiErrorMessage(err, 'Could not load events for this run'));
        this.loading.set(false);
      },
    });
  }
}
