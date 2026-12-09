import { Component, inject, input, output, signal } from '@angular/core';
import { ProblemProgress } from '../models/dsa.models';
import { DsaService } from '../services/dsa.service';

/** "Done elsewhere" checkbox: marks a problem solved outside this platform (counts as solved). */
@Component({
  selector: 'app-dsa-done-elsewhere',
  standalone: true,
  template: `
    <label
      class="inline-flex cursor-pointer items-center gap-1.5 text-xs"
      style="color: var(--text-muted)"
      title="Solved outside this platform (counts as solved)"
    >
      <input
        type="checkbox"
        class="h-4 w-4"
        [checked]="checked()"
        [disabled]="busy()"
        [attr.aria-label]="'Done ' + problemTitle() + ' elsewhere'"
        data-testid="dsa-done-elsewhere"
        (change)="toggle($event)"
      />
      {{ compact() ? 'Done' : 'Done elsewhere' }}
    </label>
  `,
})
export class DoneElsewhereComponent {
  private readonly dsa = inject(DsaService);

  readonly slug = input.required<string>();
  readonly problemTitle = input.required<string>();
  readonly checked = input(false);
  readonly compact = input(false);
  readonly changed = output<ProblemProgress>();
  readonly busy = signal(false);

  toggle(event: Event): void {
    const box = event.target as HTMLInputElement;
    const done = box.checked;
    this.busy.set(true);
    this.dsa.setSolvedElsewhere(this.slug(), done).subscribe({
      next: (progress) => {
        this.busy.set(false);
        this.changed.emit(progress);
      },
      error: () => {
        box.checked = !done;
        this.busy.set(false);
      },
    });
  }
}
