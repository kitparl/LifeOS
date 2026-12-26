import { Component, DestroyRef, OnInit, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subscription } from 'rxjs';
import { LucideDynamicIcon, LucideRefreshCw, provideLucideIcons } from '@lucide/angular';
import { ConfirmService } from '../../shared/confirm/confirm.service';
import { PaginatedListState } from '../../shared/pagination/paginated-list.state';
import { TabHubComponent, TabHubItem } from '../../shared/tab-hub/tab-hub.component';
import { ExpenseFormComponent } from './components/expense-form.component';
import { ExpensesTabComponent } from './components/expenses-tab.component';
import { IncomeFormComponent } from './components/income-form.component';
import { IncomeTabComponent } from './components/income-tab.component';
import { ForecloseFormComponent } from './components/foreclose-form.component';
import { LoanFormComponent } from './components/loan-form.component';
import { LoansTabComponent } from './components/loans-tab.component';
import { OverviewTabComponent } from './components/overview-tab.component';
import { PartPaymentFormComponent } from './components/part-payment-form.component';
import { PeriodFilterComponent } from './components/period-filter.component';
import { RecurringFormComponent } from './components/recurring-form.component';
import { RecurringTabComponent } from './components/recurring-tab.component';
import { SplitsTabComponent } from './components/splits-tab.component';
import {
  Expense,
  ExpenseBreakdown,
  ExpenseKind,
  ExpensePayload,
  FinanceOverview,
  Income,
  IncomePayload,
  Loan,
  LoanEMI,
  LoanForeclosurePayload,
  LoanPartPaymentPayload,
  LoanPayload,
  LoanSummary,
  PeriodSelection,
  RecurringExpense,
  RecurringPayload,
  UpcomingItem,
} from './models/finance.models';
import { FinanceService } from './services/finance.service';
import { defaultPeriod } from './utils/period';
import { SplitHistoryItem } from '../splits/models/split.models';
import { SplitsApiService } from '../splits/services/splits-api.service';

type FinanceTab = 'overview' | 'income' | 'expenses' | 'recurring' | 'loans' | 'splits';

/**
 * Finance shell. Opens on the current calendar month and stays there — it never
 * jumps to another month just because this one is empty.
 */
@Component({
  selector: 'app-finance-page',
  standalone: true,
  imports: [
    TabHubComponent,
    PeriodFilterComponent,
    OverviewTabComponent,
    ExpensesTabComponent,
    IncomeTabComponent,
    RecurringTabComponent,
    LoansTabComponent,
    SplitsTabComponent,
    ExpenseFormComponent,
    IncomeFormComponent,
    RecurringFormComponent,
    LoanFormComponent,
    PartPaymentFormComponent,
    ForecloseFormComponent,
    LucideDynamicIcon,
  ],
  providers: [provideLucideIcons(LucideRefreshCw)],
  template: `
    <div class="space-y-3">
      <app-tab-hub [tabs]="tabs" [activeId]="activeTab()" [wrap]="true" (tabChange)="setTab($event)">
        @if (activeTab() !== 'splits') {
          <div class="flex flex-wrap items-center gap-2 pb-1">
            <app-finance-period-filter [period]="period()" (periodChange)="setPeriod($event)" />
            <button
              type="button"
              class="btn-ghost !min-h-auto !px-1 !py-0.5"
              data-testid="finance-sync-recurring"
              title="Sync recurring expenses for the selected period (adds due and restores deleted ones)"
              aria-label="Sync recurring expenses for the selected period"
              [disabled]="syncing()"
              (click)="syncRecurring()"
            >
              <svg
                class="h-4 w-4 pointer-events-none"
                [class.animate-spin]="syncing()"
                lucideIcon="refresh-cw"
                aria-hidden="true"
              ></svg>
            </button>
            @if (overview()) {
              <p class="text-xs" style="color: var(--text-muted)">{{ overview()!.label }}</p>
            }
          </div>
        }
      </app-tab-hub>

      @if (error()) {
        <p class="text-sm" style="color: var(--danger)">{{ error() }}</p>
      }

      @switch (activeTab()) {
        @case ('overview') {
          <app-finance-overview-tab
            [overview]="overview()"
            [breakdown]="breakdown()"
            [recentExpenses]="recentExpenses()"
            [upcoming]="upcoming()"
            [activeLoans]="activeLoans()"
            [loanSummary]="loanSummary()"
            (openLoans)="setTab('loans')"
          />
        }
        @case ('expenses') {
          <app-finance-expenses-tab
            [expenses]="expenses()"
            [projected]="projectedExpenses()"
            [categories]="expenseCategories()"
            [kind]="kindFilter()"
            [category]="categoryFilter()"
            [paging]="expensePaging"
            [totalAmount]="expenseTotal()"
            (add)="openExpenseForm(null)"
            (edit)="openExpenseForm($event)"
            (remove)="confirmDeleteExpense($event)"
            (kindChange)="setKindFilter($event)"
            (categoryChange)="setCategoryFilter($event)"
            (pageChange)="setExpensePage($event)"
          />
        }
        @case ('income') {
          <app-finance-income-tab
            [income]="income()"
            [paging]="incomePaging"
            [totalAmount]="incomeTotal()"
            (add)="openIncomeForm(null)"
            (edit)="openIncomeForm($event)"
            (remove)="confirmDeleteIncome($event)"
            (pageChange)="setIncomePage($event)"
          />
        }
        @case ('recurring') {
          <app-finance-recurring-tab
            [recurring]="recurring()"
            (add)="openRecurringForm(null)"
            (edit)="openRecurringForm($event)"
            (toggleActive)="toggleRecurring($event)"
            (remove)="confirmDeleteRecurring($event)"
          />
        }
        @case ('loans') {
          <app-finance-loans-tab
            [loans]="loans()"
            [summary]="loanSummary()"
            [expandedLoanId]="expandedLoanId()"
            [emis]="emis()"
            (add)="openLoanForm(null)"
            (edit)="openLoanForm($event)"
            (partPayment)="openPartPaymentForm($event)"
            (foreclose)="openForecloseForm($event)"
            (reactivate)="reactivateLoan($event)"
            (deleteLoan)="confirmDeleteLoan($event)"
            (toggleSchedule)="toggleSchedule($event)"
            (pay)="payEmi($event)"
          />
        }
        @case ('splits') {
          <app-finance-splits-tab [history]="splitHistory()" />
        }
      }

      <app-expense-form
        [open]="expenseFormOpen()"
        [expense]="editingExpense()"
        [categories]="expenseCategories()"
        (closed)="expenseFormOpen.set(false)"
        (saved)="saveExpense($event)"
        (savedRecurring)="saveExpenseAsRecurring($event)"
        (categoryCreated)="rememberCategory($event, 'expense')"
      />

      <app-income-form
        [open]="incomeFormOpen()"
        [income]="editingIncome()"
        [categories]="incomeCategories()"
        (closed)="incomeFormOpen.set(false)"
        (saved)="saveIncome($event)"
        (categoryCreated)="rememberCategory($event, 'income')"
      />

      <app-recurring-form
        [open]="recurringFormOpen()"
        [recurring]="editingRecurring()"
        [categories]="expenseCategories()"
        (closed)="recurringFormOpen.set(false)"
        (saved)="saveRecurring($event)"
        (categoryCreated)="rememberCategory($event, 'expense')"
      />

      <app-loan-form
        [open]="loanFormOpen()"
        [loan]="editingLoan()"
        (closed)="loanFormOpen.set(false)"
        (saved)="saveLoan($event)"
      />

      <app-part-payment-form
        [open]="partPaymentFormOpen()"
        (closed)="partPaymentFormOpen.set(false)"
        (saved)="savePartPayment($event)"
      />

      <app-foreclose-form
        [open]="forecloseFormOpen()"
        (closed)="forecloseFormOpen.set(false)"
        (saved)="saveForeclosure($event)"
      />
    </div>
  `,
})
export class FinancePageComponent implements OnInit {
  private readonly finance = inject(FinanceService);
  private readonly splits = inject(SplitsApiService);
  private readonly confirm = inject(ConfirmService);

  readonly tabs: TabHubItem[] = [
    { id: 'overview', label: 'Overview' },
    { id: 'income', label: 'Income' },
    { id: 'expenses', label: 'Expenses' },
    { id: 'recurring', label: 'Recurring' },
    { id: 'loans', label: 'Loans' },
    { id: 'splits', label: 'Splits' },
  ];

  readonly activeTab = signal<FinanceTab>('overview');
  readonly period = signal<PeriodSelection>(defaultPeriod());
  readonly error = signal<string | null>(null);
  readonly syncing = signal(false);

  readonly overview = signal<FinanceOverview | null>(null);
  readonly breakdown = signal<ExpenseBreakdown | null>(null);
  readonly recentExpenses = signal<Expense[]>([]);
  readonly upcoming = signal<UpcomingItem[]>([]);
  readonly loanSummary = signal<LoanSummary | null>(null);

  readonly expenses = signal<Expense[]>([]);
  readonly expenseTotal = signal(0);
  readonly projectedExpenses = signal<UpcomingItem[]>([]);
  readonly income = signal<Income[]>([]);
  readonly incomeTotal = signal(0);
  readonly recurring = signal<RecurringExpense[]>([]);
  readonly loans = signal<Loan[]>([]);
  readonly emis = signal<LoanEMI[]>([]);
  readonly splitHistory = signal<SplitHistoryItem[]>([]);
  readonly expandedLoanId = signal<string | null>(null);

  readonly expenseCategories = signal<string[]>([]);
  readonly incomeCategories = signal<string[]>([]);
  readonly kindFilter = signal<ExpenseKind | null>(null);
  readonly categoryFilter = signal<string | null>(null);

  readonly expenseFormOpen = signal(false);
  readonly incomeFormOpen = signal(false);
  readonly recurringFormOpen = signal(false);
  readonly loanFormOpen = signal(false);
  readonly partPaymentFormOpen = signal(false);
  readonly forecloseFormOpen = signal(false);
  readonly editingExpense = signal<Expense | null>(null);
  readonly editingIncome = signal<Income | null>(null);
  readonly editingRecurring = signal<RecurringExpense | null>(null);
  readonly editingLoan = signal<Loan | null>(null);
  readonly partPaymentLoan = signal<Loan | null>(null);
  readonly forecloseLoan = signal<Loan | null>(null);

  readonly expensePaging = new PaginatedListState();
  readonly incomePaging = new PaginatedListState();

  readonly activeLoans = signal<Loan[]>([]);

  private readonly destroyRef = inject(DestroyRef);
  private overviewRead = new Subscription();
  private expenseRead?: Subscription;
  private incomeRead?: Subscription;

  ngOnInit(): void {
    this.destroyRef.onDestroy(() => this.overviewRead.unsubscribe());
    this.loadCategories();
    this.loadAll();
  }

  // ---- Navigation / filters -------------------------------------------

  setTab(tab: string): void {
    this.activeTab.set(tab as FinanceTab);
    this.loadActiveTab();
  }

  setPeriod(period: PeriodSelection): void {
    this.period.set(period);
    this.expensePaging.setPage(1);
    this.incomePaging.setPage(1);
    this.loadAll();
  }

  /** Materialise recurring expenses due through the selected period's end —
   * reads only generate up to today, so this is how future months get filled. */
  syncRecurring(): void {
    this.syncing.set(true);
    this.finance.syncRecurring(this.period()).subscribe({
      next: () => {
        this.syncing.set(false);
        this.loadAll();
      },
      error: () => {
        this.syncing.set(false);
        this.error.set('Could not sync recurring expenses.');
      },
    });
  }

  setKindFilter(kind: ExpenseKind | null): void {
    this.kindFilter.set(kind);
    this.expensePaging.setPage(1);
    this.loadExpenses();
  }

  setCategoryFilter(category: string | null): void {
    this.categoryFilter.set(category);
    this.expensePaging.setPage(1);
    this.loadExpenses();
  }

  setExpensePage(page: number): void {
    this.expensePaging.setPage(page);
    this.loadExpenses();
  }

  setIncomePage(page: number): void {
    this.incomePaging.setPage(page);
    this.loadIncome();
  }

  // ---- Loading ---------------------------------------------------------

  private loadAll(): void {
    this.loadOverview();
    this.loadActiveTab();
  }

  private loadActiveTab(): void {
    switch (this.activeTab()) {
      case 'expenses':
        this.loadExpenses();
        break;
      case 'income':
        this.loadIncome();
        break;
      case 'recurring':
        this.loadRecurring();
        break;
      case 'loans':
        this.loadLoans();
        break;
      case 'splits':
        this.loadSplitHistory();
        break;
      default:
        this.loadOverview();
    }
  }

  private loadSplitHistory(): void {
    this.splits.history().subscribe({
      next: (items) => this.splitHistory.set(items),
      error: () => this.error.set('Could not load your split groups.'),
    });
  }

  private loadOverview(): void {
    this.overviewRead.unsubscribe();
    this.overviewRead = new Subscription();
    const period = this.period();
    this.overviewRead.add(this.finance.overview(period).subscribe({
      next: (data) => this.overview.set(data),
      error: () => this.error.set('Could not load the finance overview.'),
    }));
    this.overviewRead.add(this.finance.breakdown(period).subscribe({ next: (data) => this.breakdown.set(data) }));
    this.overviewRead.add(this.finance
      .listExpenses(period, { limit: 5, offset: 0 })
      .subscribe({ next: (result) => this.recentExpenses.set(result.items) }));
    this.finance.upcoming(30).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({ next: (items) => this.upcoming.set(items) });
    this.finance.loanSummary().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({ next: (summary) => this.loanSummary.set(summary) });
    this.finance.listLoans('ACTIVE').pipe(takeUntilDestroyed(this.destroyRef)).subscribe({ next: (loans) => this.activeLoans.set(loans) });
  }

  private loadExpenses(): void {
    this.expenseRead?.unsubscribe();
    this.expenseRead = this.finance
      .listExpenses(this.period(), {
        kind: this.kindFilter(),
        category: this.categoryFilter(),
        limit: this.expensePaging.pageSize,
        offset: this.expensePaging.offset,
      })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          this.expenses.set(result.items);
          this.expenseTotal.set(result.totalAmount);
          this.expensePaging.total = result.total;
        },
        error: () => this.error.set('Could not load expenses.'),
      });
    this.expenseRead.add(
      this.finance
        .projectedExpenses(this.period(), { kind: this.kindFilter(), category: this.categoryFilter() })
        .pipe(takeUntilDestroyed(this.destroyRef))
        .subscribe({
          next: (items) => this.projectedExpenses.set(items),
          error: () => this.error.set('Could not load projected EMIs.'),
        }),
    );
  }

  private loadIncome(): void {
    this.incomeRead?.unsubscribe();
    this.incomeRead = this.finance
      .listIncome(this.period(), {
        limit: this.incomePaging.pageSize,
        offset: this.incomePaging.offset,
      })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          this.income.set(result.items);
          this.incomeTotal.set(result.totalAmount);
          this.incomePaging.total = result.total;
        },
        error: () => this.error.set('Could not load income.'),
      });
  }

  private loadRecurring(): void {
    this.finance.listRecurring().subscribe({ next: (items) => this.recurring.set(items) });
  }

  private loadLoans(): void {
    this.finance.listLoans().subscribe({ next: (items) => this.loans.set(items) });
    this.finance.loanSummary().subscribe({ next: (summary) => this.loanSummary.set(summary) });
  }

  private loadCategories(): void {
    this.finance.categories().subscribe({
      next: (options) => {
        this.expenseCategories.set(options.expense);
        this.incomeCategories.set(options.income);
      },
    });
  }

  rememberCategory(name: string, type: 'expense' | 'income'): void {
    this.finance.createCategory(name, type).subscribe({
      next: (options) => {
        this.expenseCategories.set(options.expense);
        this.incomeCategories.set(options.income);
      },
    });
  }

  // ---- Expenses --------------------------------------------------------

  openExpenseForm(expense: Expense | null): void {
    this.editingExpense.set(expense);
    this.expenseFormOpen.set(true);
  }

  saveExpense(payload: ExpensePayload): void {
    const editing = this.editingExpense();
    const request = editing
      ? this.finance.updateExpense(editing.id, payload)
      : this.finance.createExpense(payload);
    request.subscribe({
      next: () => {
        this.expenseFormOpen.set(false);
        this.loadCategories();
        this.loadOverview();
        this.loadExpenses();
      },
      error: () => this.error.set('Could not save the expense.'),
    });
  }

  /** "Repeat monthly" from the expense form creates a recurring definition,
   * not a one-off expense — generation immediately materialises today's row. */
  saveExpenseAsRecurring(payload: RecurringPayload): void {
    this.finance.createRecurring(payload).subscribe({
      next: () => {
        this.expenseFormOpen.set(false);
        this.loadCategories();
        this.loadOverview();
        this.loadExpenses();
        if (this.activeTab() === 'recurring') this.loadRecurring();
      },
      error: () => this.error.set('Could not save the recurring expense.'),
    });
  }

  confirmDeleteExpense(expense: Expense): void {
    this.confirm
      .confirm(`Delete "${expense.title || expense.category}"?`, 'Delete expense')
      .then((confirmed) => {
        if (!confirmed) return;
        this.finance.deleteExpense(expense.id).subscribe({
          next: () => {
            this.loadOverview();
            this.loadExpenses();
          },
        });
      });
  }

  // ---- Income ----------------------------------------------------------

  openIncomeForm(income: Income | null): void {
    this.editingIncome.set(income);
    this.incomeFormOpen.set(true);
  }

  saveIncome(payload: IncomePayload): void {
    const editing = this.editingIncome();
    const request = editing
      ? this.finance.updateIncome(editing.id, payload)
      : this.finance.createIncome(payload);
    request.subscribe({
      next: () => {
        this.incomeFormOpen.set(false);
        this.loadCategories();
        this.loadOverview();
        this.loadIncome();
      },
      error: () => this.error.set('Could not save the income record.'),
    });
  }

  confirmDeleteIncome(income: Income): void {
    this.confirm
      .confirm(`Delete "${income.title || income.category}"?`, 'Delete income')
      .then((confirmed) => {
        if (!confirmed) return;
        this.finance.deleteIncome(income.id).subscribe({
          next: () => {
            this.loadOverview();
            this.loadIncome();
          },
        });
      });
  }

  // ---- Recurring -------------------------------------------------------

  openRecurringForm(recurring: RecurringExpense | null): void {
    this.editingRecurring.set(recurring);
    this.recurringFormOpen.set(true);
  }

  saveRecurring(payload: RecurringPayload): void {
    const editing = this.editingRecurring();
    const request = editing
      ? this.finance.updateRecurring(editing.id, payload)
      : this.finance.createRecurring(payload);
    request.subscribe({
      next: () => {
        this.recurringFormOpen.set(false);
        this.loadCategories();
        this.loadRecurring();
        this.loadOverview();
      },
      error: () => this.error.set('Could not save the recurring expense.'),
    });
  }

  toggleRecurring(item: RecurringExpense): void {
    this.finance.updateRecurring(item.id, { is_active: !item.is_active }).subscribe({
      next: () => {
        this.loadRecurring();
        this.loadOverview();
      },
    });
  }

  confirmDeleteRecurring(item: RecurringExpense): void {
    this.confirm
      .confirm(
        `Delete "${item.title}"? Expenses it already created are kept.`,
        'Delete recurring expense',
      )
      .then((confirmed) => {
        if (!confirmed) return;
        this.finance.deleteRecurring(item.id).subscribe({ next: () => this.loadRecurring() });
      });
  }

  // ---- Loans -----------------------------------------------------------

  openLoanForm(loan: Loan | null): void {
    this.editingLoan.set(loan);
    this.loanFormOpen.set(true);
  }

  saveLoan(payload: LoanPayload): void {
    const editing = this.editingLoan();
    const request = editing ? this.finance.updateLoan(editing.id, payload) : this.finance.createLoan(payload);
    request.subscribe({
      next: () => {
        this.loanFormOpen.set(false);
        this.loadLoans();
        this.loadOverview();
        // Editing tenure/dates/EMI day regenerates the unpaid tail of the
        // schedule (new row ids) — an already-open schedule view must refetch.
        if (editing) this.refreshScheduleIfOpen(editing.id);
      },
      error: () => this.error.set('Could not save the loan.'),
    });
  }

  openPartPaymentForm(loan: Loan): void {
    this.partPaymentLoan.set(loan);
    this.partPaymentFormOpen.set(true);
  }

  savePartPayment(payload: LoanPartPaymentPayload): void {
    const loan = this.partPaymentLoan();
    if (!loan) return;
    this.finance.addPartPayment(loan.id, payload).subscribe({
      next: () => {
        this.partPaymentFormOpen.set(false);
        this.loadLoans();
        this.loadOverview();
        this.refreshScheduleIfOpen(loan.id);
      },
      error: () => this.error.set('Could not record the part payment.'),
    });
  }

  openForecloseForm(loan: Loan): void {
    this.forecloseLoan.set(loan);
    this.forecloseFormOpen.set(true);
  }

  saveForeclosure(payload: LoanForeclosurePayload): void {
    const loan = this.forecloseLoan();
    if (!loan) return;
    this.finance.foreclose(loan.id, payload).subscribe({
      next: () => {
        this.forecloseFormOpen.set(false);
        this.loadLoans();
        this.refreshScheduleIfOpen(loan.id);
      },
      error: () => this.error.set('Could not foreclose the loan.'),
    });
  }

  reactivateLoan(loan: Loan): void {
    this.finance.reactivate(loan.id).subscribe({
      next: () => {
        this.loadLoans();
        this.refreshScheduleIfOpen(loan.id);
      },
    });
  }

  confirmDeleteLoan(loan: Loan): void {
    this.confirm
      .confirm(
        `Are you sure you want to delete "${loan.name}"? This will also remove its EMI schedule and ` +
          `repayment records. This action cannot be undone.`,
        'Delete loan',
      )
      .then((confirmed) => {
        if (!confirmed) return;
        this.finance.deleteLoan(loan.id).subscribe({
          next: () => {
            if (this.expandedLoanId() === loan.id) {
              this.expandedLoanId.set(null);
              this.emis.set([]);
            }
            this.loadLoans();
            this.loadOverview();
          },
          error: () => this.error.set('Could not delete the loan.'),
        });
      });
  }

  toggleSchedule(loan: Loan): void {
    if (this.expandedLoanId() === loan.id) {
      this.expandedLoanId.set(null);
      this.emis.set([]);
      return;
    }
    this.expandedLoanId.set(loan.id);
    this.finance.listEmis(loan.id).subscribe({ next: (items) => this.emis.set(items) });
  }

  payEmi(emi: LoanEMI): void {
    this.finance.payEmi(emi.loan_id, emi.id).subscribe({
      next: () => {
        this.loadLoans();
        this.loadOverview();
        this.refreshScheduleIfOpen(emi.loan_id);
      },
      error: () => this.error.set('Could not mark the EMI as paid.'),
    });
  }

  private refreshScheduleIfOpen(loanId: string): void {
    if (this.expandedLoanId() !== loanId) return;
    this.finance.listEmis(loanId).subscribe({ next: (items) => this.emis.set(items) });
  }
}
