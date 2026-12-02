import { Component, EventEmitter, Input, Output, signal } from '@angular/core';
import { pad2 } from '../../../core/utils/date';
import { DateInputComponent } from '../../../shared/date-input/date-input.component';
import { PeriodSelection } from '../models/finance.models';
import { ALL_MONTHS, currentMonth, currentYear, periodFromYearMonth } from '../utils/period';

/**
 * Month picker for the whole Finance module (the app's shared calendar, so past and future
 * months are selectable). Defaults to the current month; "Whole year" covers the picked year.
 */
@Component({
  selector: 'app-finance-period-filter',
  standalone: true,
  imports: [DateInputComponent],
  template: `
    <div class="flex flex-wrap items-center gap-2 text-xs" style="color: var(--text-muted)">
      <app-date-input
        class="w-44"
        mode="month"
        inputClass="input-field !py-1 text-xs"
        ariaLabel="Month"
        testId="finance-month-filter"
        [clearable]="false"
        [value]="monthValue()"
        (valueChange)="setMonth($event)"
      />
      <button
        type="button"
        class="chip cursor-pointer"
        data-testid="finance-whole-year"
        [attr.aria-pressed]="wholeYear()"
        [style.background]="wholeYear() ? 'var(--primary-soft)' : null"
        [style.border-color]="wholeYear() ? 'var(--primary)' : null"
        [style.color]="wholeYear() ? 'var(--primary-hover)' : null"
        (click)="toggleWholeYear()"
      >
        Whole year
      </button>
    </div>
  `,
})
export class PeriodFilterComponent {
  @Input({ required: true }) period!: PeriodSelection;
  @Output() readonly periodChange = new EventEmitter<PeriodSelection>();

  readonly year = signal(currentYear());
  readonly month = signal(currentMonth());
  readonly wholeYear = signal(false);

  monthValue(): string {
    return `${this.year()}-${pad2(this.month())}`;
  }

  setMonth(value: string): void {
    const [year, month] = value.split('-').map(Number);
    if (!year || !month) return;
    this.year.set(year);
    this.month.set(month);
    this.wholeYear.set(false);
    this.emit();
  }

  toggleWholeYear(): void {
    this.wholeYear.update((on) => !on);
    this.emit();
  }

  private emit(): void {
    this.periodChange.emit(periodFromYearMonth(this.year(), this.wholeYear() ? ALL_MONTHS : this.month()));
  }
}
