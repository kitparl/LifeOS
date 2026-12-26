import { DatePipe } from '@angular/common';
import { Component, EventEmitter, Input, Output, inject } from '@angular/core';
import { CurrencyPreferencesService } from '../../../core/services/currency-preferences.service';
import { ListPaginatorComponent } from '../../../shared/pagination/list-paginator.component';
import { PaginatedListState } from '../../../shared/pagination/paginated-list.state';
import { Expense, ExpenseKind, UpcomingItem } from '../models/finance.models';

/**
 * Expense list for the selected period, newest first, with All/Soft/Hard/Category filters.
 * Future EMIs in the period are listed first as projected rows; they are not
 * expenses yet, so they stay out of the total and cannot be edited here.
 */
@Component({
  selector: 'app-finance-expenses-tab',
  standalone: true,
  imports: [DatePipe, ListPaginatorComponent],
  template: `
    <div class="space-y-3">
      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          class="text-xs"
          [class.btn-primary]="!kind"
          [class.btn-secondary]="kind"
          (click)="kindChange.emit(null)"
        >All</button>
        <button
          type="button"
          class="text-xs"
          [class.btn-primary]="kind === 'soft'"
          [class.btn-secondary]="kind !== 'soft'"
          (click)="kindChange.emit('soft')"
        >Soft</button>
        <button
          type="button"
          class="text-xs"
          [class.btn-primary]="kind === 'hard'"
          [class.btn-secondary]="kind !== 'hard'"
          (click)="kindChange.emit('hard')"
        >Hard</button>

        <select
          class="input-field !w-auto text-xs"
          [value]="category ?? ''"
          (change)="onCategory($event)"
        >
          <option value="">All categories</option>
          @for (option of categories; track option) {
            <option [value]="option">{{ option }}</option>
          }
        </select>

        <p class="text-xs sm:ml-auto" style="color: var(--text-muted)" data-testid="finance-expenses-total">
          Total: <span class="font-medium">{{ money(totalAmount) }}</span>
          @if (projected.length) {
            · Projected: <span class="font-medium">{{ money(projectedTotal) }}</span>
          }
        </p>

        <button type="button" class="btn-primary text-xs" (click)="add.emit()">
          + Add Expense
        </button>
      </div>

      <div class="panel !p-0 overflow-hidden">
        @if (expenses.length || projected.length) {
          <ul class="divide-y divide-[var(--xp-border)] text-sm">
            @if (paging.currentPage === 1) {
              @for (item of projected; track item.loan_emi_id) {
                <li class="flex items-center justify-between gap-2 px-3 py-2" data-testid="finance-projected-emi">
                  <div class="min-w-0">
                    <p class="truncate">
                      {{ item.title }}
                      <span class="text-xs" style="color: var(--text-muted)">· projected</span>
                    </p>
                    <p class="text-xs" style="color: var(--text-muted)">
                      {{ item.due_date | date: 'dd MMM' }} · Loan EMI
                    </p>
                  </div>
                  <div class="flex shrink-0 items-center gap-2">
                    <span class="chip text-xs">Hard</span>
                    <span class="font-medium" style="color: var(--text-muted)">{{ money(item.amount) }}</span>
                  </div>
                </li>
              }
            }
            @for (expense of expenses; track expense.id) {
              <li class="flex items-center justify-between gap-2 px-3 py-2">
                <div class="min-w-0">
                  <p class="truncate">
                    {{ expense.title || expense.category }}
                    @if (expense.loan_emi_id) {
                      <span class="text-xs" style="color: var(--text-muted)">· from loan</span>
                    } @else if (expense.recurring_id) {
                      <span class="text-xs" style="color: var(--text-muted)">· recurring</span>
                    }
                  </p>
                  <p class="text-xs" style="color: var(--text-muted)">
                    {{ expense.txn_date | date: 'dd MMM' }} · {{ expense.category }}
                  </p>
                </div>
                <div class="flex shrink-0 items-center gap-2">
                  <span class="chip text-xs">{{ expense.expense_kind === 'hard' ? 'Hard' : 'Soft' }}</span>
                  <span class="font-medium">{{ money(expense.amount) }}</span>
                  <button type="button" class="text-xs" (click)="edit.emit(expense)">Edit</button>
                  <button
                    type="button"
                    class="text-xs"
                    style="color: var(--danger)"
                    (click)="remove.emit(expense)"
                  >Delete</button>
                </div>
              </li>
            }
          </ul>
          @if (expenses.length) {
            <app-list-paginator
              [total]="paging.total"
              [pageSize]="paging.pageSize"
              [currentPage]="paging.currentPage"
              (pageChange)="pageChange.emit($event)"
            />
          }
        } @else {
          <p class="p-3 text-sm" style="color: var(--text-muted)">
            No expenses match this period and filter.
          </p>
        }
      </div>
    </div>
  `,
})
export class ExpensesTabComponent {
  private readonly currency = inject(CurrencyPreferencesService);

  @Input() expenses: Expense[] = [];
  /** Pending EMIs due later in the period, not yet recorded as expenses. */
  @Input() projected: UpcomingItem[] = [];
  @Input() categories: string[] = [];
  @Input() kind: ExpenseKind | null = null;
  @Input() category: string | null = null;
  /** Sum of every expense matching the period and filters, across all pages. */
  @Input() totalAmount = 0;
  @Input({ required: true }) paging!: PaginatedListState;

  @Output() readonly add = new EventEmitter<void>();
  @Output() readonly edit = new EventEmitter<Expense>();
  @Output() readonly remove = new EventEmitter<Expense>();
  @Output() readonly kindChange = new EventEmitter<ExpenseKind | null>();
  @Output() readonly categoryChange = new EventEmitter<string | null>();
  @Output() readonly pageChange = new EventEmitter<number>();

  get projectedTotal(): number {
    return this.projected.reduce((sum, item) => sum + item.amount, 0);
  }

  onCategory(event: Event): void {
    const value = (event.target as HTMLSelectElement).value;
    this.categoryChange.emit(value || null);
  }

  money(amount: number | null | undefined): string {
    return this.currency.format(amount);
  }
}
