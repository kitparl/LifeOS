import { TestBed } from '@angular/core/testing';
import { CurrencyPreferencesService } from '../../../core/services/currency-preferences.service';
import { PaginatedListState } from '../../../shared/pagination/paginated-list.state';
import { UpcomingItem } from '../models/finance.models';
import { ExpensesTabComponent } from './expenses-tab.component';

function emi(overrides: Partial<UpcomingItem>): UpcomingItem {
  return {
    due_date: '2027-01-05',
    title: 'Home Loan EMI',
    amount: 15000,
    source: 'loan_emi',
    loan_id: 'loan-1',
    loan_emi_id: 'emi-1',
    recurring_id: null,
    ...overrides,
  };
}

describe('ExpensesTabComponent (Finance → Expenses)', () => {
  beforeEach(() =>
    TestBed.configureTestingModule({
      providers: [{ provide: CurrencyPreferencesService, useValue: { format: (n: number) => `₹${n}` } }],
    }),
  );

  function render(projected: UpcomingItem[], page = 1): HTMLElement {
    const fixture = TestBed.createComponent(ExpensesTabComponent);
    const paging = new PaginatedListState();
    paging.setPage(page);
    fixture.componentInstance.paging = paging;
    fixture.componentInstance.projected = projected;
    fixture.componentInstance.totalAmount = 0;
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  it('lists future EMIs as projected rows without edit/delete and keeps them out of the total', () => {
    const root = render([emi({}), emi({ title: 'Car Loan EMI', amount: 5000, loan_emi_id: 'emi-2' })]);
    const rows = Array.from(root.querySelectorAll('[data-testid="finance-projected-emi"]'));
    expect(rows.length).toBe(2);
    expect(rows[0].textContent).toContain('Home Loan EMI');
    expect(rows[0].textContent).toContain('projected');
    expect(rows[0].textContent).toContain('05 Jan · Loan EMI');
    expect(rows[0].querySelector('button')).toBeNull();

    const total = root.querySelector('[data-testid="finance-expenses-total"]')!.textContent!;
    expect(total).toContain('Total: ₹0');
    expect(total).toContain('Projected: ₹20000');
    expect(root.textContent).not.toContain('No expenses match');
  });

  it('shows projected rows only on the first page', () => {
    const root = render([emi({})], 2);
    expect(root.querySelectorAll('[data-testid="finance-projected-emi"]').length).toBe(0);
  });
});
