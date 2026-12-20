"""Income, expenses, recurring expenses and budgets. Loans and EMIs are read only. Bill splitting is not exposed."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.modules.finance.schemas import (
    BudgetCreate,
    BudgetResponse,
    CategoryOptions,
    CategoryTotal,
    EMIStatus,
    EntrySort,
    ExpenseCreate,
    ExpenseKind,
    ExpenseResponse,
    ExpenseUpdate,
    FinanceOverview,
    IncomeCreate,
    IncomeResponse,
    IncomeUpdate,
    LoanEMIResponse,
    LoanResponse,
    LoanStatus,
    RecurringCreate,
    RecurringResponse,
    RecurringUpdate,
    UpcomingItem,
)
from app.modules.finance.service import FinanceService

from ..errors import Refused, require_distinct
from ..registry import Brief, Context, Input, NamedWrite, Page, Registry, Write
from .common import LongText, SearchText, changes
from .dates import CalendarDate, Day, day_for
from .productivity import KEYS, Results, Saved
from .tasks import EntityId

Amount = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Category = Annotated[str, Field(min_length=1, max_length=32)]
EntryTitle = Annotated[str, Field(min_length=1, max_length=300)]
Kind = Annotated[ExpenseKind, Field(description="hard is a fixed commitment such as rent, soft is everyday spending")]
DayOfMonth = Annotated[int, Field(ge=1, le=31)]


class Period(Input):
    period: Literal["this_month", "last_month", "this_year", "all_time", "custom"] = "this_month"
    start: CalendarDate | None = Field(None, description="Only with custom.")
    end: CalendarDate | None = Field(None, description="Only with custom. Included.")

    def bounds(self) -> dict[str, object]:
        dates = (self.start, self.end)
        if any(dates) if self.period != "custom" else not all(dates):
            raise Refused("custom_period_needs_start_and_end", "period", "start", "end")
        if self.period == "all_time":
            return {"preset": "custom", "start": date(1900, 1, 1), "end": date.max}
        return {"preset": self.period, "start": self.start, "end": self.end}


class Overview(FinanceOverview):
    categories: list[CategoryTotal]


class IncomeFilter(Period, Brief, Page):
    query: SearchText | None = None
    sort: EntrySort = "newest"


class ExpenseFilter(IncomeFilter):
    expense_kind: ExpenseKind | None = None
    category: Category | None = None


class Expenses(BaseModel):
    items: list[ExpenseResponse]
    total: int
    total_amount: float


class Incomes(BaseModel):
    items: list[IncomeResponse]
    total: int
    total_amount: float


class LoanFilter(Page):
    status: LoanStatus | None = None


class Loans(BaseModel):
    items: list[LoanResponse]
    total: int
    active_loans: int
    monthly_emi_total: float


class RecurringFilter(Page):
    active_only: bool = False


class LoanPage(Page):
    loan_id: EntityId
    status: EMIStatus | None = None


class Horizon(Page):
    days: int = Field(30, ge=1, le=90, strict=True)


class NewExpense(NamedWrite):
    title: EntryTitle
    amount: Amount
    txn_date: Day
    expense_kind: Kind
    category: Category = "Other"
    notes: LongText | None = None


class ExpensePatch(Write):
    expense_id: EntityId
    title: EntryTitle | None = None
    amount: Amount | None = None
    txn_date: Day | None = None
    expense_kind: Kind | None = None
    category: Category | None = None
    notes: LongText | None = None


class NewIncome(NamedWrite):
    title: EntryTitle
    amount: Amount
    txn_date: Day
    category: Category
    is_recurring: bool = Field(False, description="A label only. It does not create later entries.")
    notes: LongText | None = None


class IncomePatch(Write):
    income_id: EntityId
    title: EntryTitle | None = None
    amount: Amount | None = None
    txn_date: Day | None = None
    category: Category | None = None
    is_recurring: bool | None = None
    notes: LongText | None = None


class NewRecurring(NamedWrite):
    title: str = Field(min_length=1, max_length=200)
    amount: Amount
    start_date: CalendarDate
    day_of_month: DayOfMonth
    end_date: CalendarDate | None = None
    expense_kind: Kind = "hard"
    category: Category = "Other"
    notes: LongText | None = None


class RecurringPatch(Write):
    recurring_id: EntityId
    title: str | None = Field(None, min_length=1, max_length=200)
    amount: Amount | None = None
    start_date: CalendarDate | None = None
    day_of_month: DayOfMonth | None = None
    end_date: CalendarDate | None = None
    expense_kind: Kind | None = None
    category: Category | None = None
    is_active: bool | None = None
    notes: LongText | None = None


class Budget(Write):
    category: Category
    monthly_limit: Amount


async def get_finance_overview(ctx: Context, args: Period) -> Overview:
    """Read income, expenses and spending by category for one period. Amounts carry no currency, so ask if unsure."""
    service, period = FinanceService(ctx.db), args.bounds()
    totals = await service.overview(ctx.user_id, **period)
    breakdown = await service.breakdown(ctx.user_id, **period)
    return Overview(**totals.model_dump(), categories=breakdown.categories)


async def list_expenses(ctx: Context, args: ExpenseFilter) -> Expenses:
    """List or search expenses of one period, newest first by default. total_amount covers every match, not only this page."""
    items, total, amount = await FinanceService(ctx.db).list_expenses(
        ctx.user_id, **args.bounds(), **args.model_dump(exclude={*Period.model_fields, "max_text"})
    )
    return Expenses(items=items, total=total, total_amount=amount)


async def list_income(ctx: Context, args: IncomeFilter) -> Incomes:
    """List or search income of one period, newest first by default. total_amount covers every match, not only this page."""
    items, total, amount = await FinanceService(ctx.db).list_income(
        ctx.user_id, **args.bounds(), **args.model_dump(exclude={*Period.model_fields, "max_text"})
    )
    return Incomes(items=items, total=total, total_amount=amount)


async def list_finance_categories(ctx: Context, args: Input) -> CategoryOptions:
    """List expense and income categories. Reuse one of these names before inventing a new one."""
    return await FinanceService(ctx.db).category_options(ctx.user_id)


async def list_recurring_expenses(ctx: Context, args: RecurringFilter) -> Results[RecurringResponse]:
    """List monthly recurring expenses, including paused ones by default."""
    rows = await FinanceService(ctx.db).list_recurring(ctx.user_id, args.active_only)
    return Results[RecurringResponse](items=rows[args.offset : args.offset + args.limit], total=len(rows))


async def list_budgets(ctx: Context, args: Page) -> Results[BudgetResponse]:
    """List monthly category budgets. Compare with get_finance_overview to see what is spent."""
    items, total = await FinanceService(ctx.db).list_budgets(ctx.user_id, **args.model_dump())
    return Results[BudgetResponse](items=items, total=total)


async def list_loans(ctx: Context, args: LoanFilter) -> Loans:
    """List loans with EMI progress and the total monthly EMI. Loans can only be changed in the app."""
    service = FinanceService(ctx.db)
    rows = await service.list_loans(ctx.user_id, args.status)
    summary = await service.loan_summary(ctx.user_id)
    return Loans(items=rows[args.offset : args.offset + args.limit], total=len(rows), **summary.model_dump())


async def list_loan_emis(ctx: Context, args: LoanPage) -> Results[LoanEMIResponse]:
    """List the EMI schedule of one loan. EMIs can only be changed in the app."""
    rows = await FinanceService(ctx.db).list_emis(ctx.user_id, args.loan_id, args.status)
    return Results[LoanEMIResponse](items=rows[args.offset : args.offset + args.limit], total=len(rows))


async def list_upcoming_payments(ctx: Context, args: Horizon) -> Results[UpcomingItem]:
    """List EMIs and recurring expenses due in the next days, soonest first."""
    rows = await FinanceService(ctx.db).upcoming(ctx.user_id, args.days)
    return Results[UpcomingItem](items=rows[args.offset : args.offset + args.limit], total=len(rows))


async def create_expense(ctx: Context, args: NewExpense) -> Saved:
    """Record one expense. Ask for the amount or date if missing, never guess them. Expenses with the same date and amount are returned as candidates. Loan EMIs are recorded automatically."""
    service = FinanceService(ctx.db)
    day = day_for(args.txn_date, ctx.zone)
    require_distinct(await service.transaction_candidates(ctx.user_id, "expense", day, args.amount), args.distinct_from)
    data = ExpenseCreate(**args.model_dump(exclude=KEYS | {"txn_date"}), txn_date=day)
    return Saved(id=(await service.create_expense(ctx.user_id, data)).id)


async def update_expense(ctx: Context, args: ExpensePatch) -> Saved:
    """Patch one expense. Omit unchanged fields. Expenses that belong to a loan are read only."""
    service = FinanceService(ctx.db)
    fields = changes(args, "expense_id", clearable=frozenset({"notes"}))
    if args.txn_date is not None:
        fields["txn_date"] = day_for(args.txn_date, ctx.zone)
    expense = await service.get_expense(ctx.user_id, args.expense_id)
    if expense.loan_id or expense.loan_emi_id:
        raise Refused("loan_expense_is_read_only")
    return Saved(id=(await service.update_expense(ctx.user_id, args.expense_id, ExpenseUpdate(**fields))).id)


async def create_income(ctx: Context, args: NewIncome) -> Saved:
    """Record income that was received. Ask for the amount or date if missing. Income with the same date and amount is returned as a candidate."""
    service = FinanceService(ctx.db)
    day = day_for(args.txn_date, ctx.zone)
    require_distinct(await service.transaction_candidates(ctx.user_id, "income", day, args.amount), args.distinct_from)
    data = IncomeCreate(**args.model_dump(exclude=KEYS | {"txn_date"}), txn_date=day)
    return Saved(id=(await service.create_income(ctx.user_id, data)).id)


async def update_income(ctx: Context, args: IncomePatch) -> Saved:
    """Patch one income entry. Omit unchanged fields."""
    fields = changes(args, "income_id", clearable=frozenset({"notes"}))
    if args.txn_date is not None:
        fields["txn_date"] = day_for(args.txn_date, ctx.zone)
    service = FinanceService(ctx.db)
    return Saved(id=(await service.update_income(ctx.user_id, args.income_id, IncomeUpdate(**fields))).id)


async def create_recurring_expense(ctx: Context, args: NewRecurring) -> Saved:
    """Create one monthly expense. Every due month from start_date until today is recorded at once, so confirm a past start_date first. Not for loans."""
    if args.end_date and args.end_date < args.start_date:
        raise Refused("end_before_start", "end_date")
    service = FinanceService(ctx.db)
    require_distinct(await service.recurring_candidates(ctx.user_id, args.title), args.distinct_from)
    data = RecurringCreate(**args.model_dump(exclude=KEYS))
    return Saved(id=(await service.create_recurring(ctx.user_id, data)).id)


async def update_recurring_expense(ctx: Context, args: RecurringPatch) -> Saved:
    """Patch one monthly expense, or pause it with is_active false. Recorded expenses stay as they are. An earlier start_date records the added months at once."""
    fields = changes(args, "recurring_id", clearable=frozenset({"end_date", "notes"}))
    service = FinanceService(ctx.db)
    data = RecurringUpdate(**fields)
    return Saved(id=(await service.update_recurring(ctx.user_id, args.recurring_id, data)).id)


async def set_budget(ctx: Context, args: Budget) -> Saved:
    """Set the monthly limit of one expense category. It replaces that category's current limit."""
    data = BudgetCreate(**args.model_dump(exclude={"idempotency_key"}))
    return Saved(id=(await FinanceService(ctx.db).upsert_budget(ctx.user_id, data)).id)


def register(registry: Registry) -> None:
    for handler in (
        get_finance_overview,
        list_expenses,
        list_income,
        list_finance_categories,
        list_recurring_expenses,
        list_budgets,
        list_loans,
        list_loan_emis,
        list_upcoming_payments,
    ):
        registry.register(handler, "finance", "sensitive_read", "finance:read")
    for handler in (
        create_expense,
        update_expense,
        create_income,
        update_income,
        create_recurring_expense,
        update_recurring_expense,
        set_budget,
    ):
        registry.register(
            handler,
            "finance",
            "sensitive_write",
            "finance:read",
            "finance:write",
            replaces=handler in (update_expense, update_income, update_recurring_expense, set_budget),
        )
