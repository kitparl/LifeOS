"""Finding any record through filters, order and paging, and reading less text."""

import json
from datetime import date, datetime, timedelta, timezone

from app.modules.communication.models import SpeakingPractice, WritingPractice
from app.modules.finance.schemas import LoanCreate
from app.modules.finance.service import FinanceService
from app.modules.health.models import HealthMeasurement
from app.modules.memory.models import AiMemoryItem
from app.modules.news.models import NewsSavedArticle
from app.modules.qa.models import QAEntry
from app.modules.sticky_notes.models import StickyNote
from app.modules.tasks.models import Task
from app.modules.travel.models import TravelPlace, TravelTrip
from app.modules.wishlist.models import WishlistItem

# 20:00 UTC is already the next day in the profile timezone, Asia/Kolkata.
FIRST = datetime(2026, 1, 1, 20, tzinfo=timezone.utc)
LONG = "x" * 500


def at(day: int) -> dict[str, datetime]:
    moment = FIRST + timedelta(days=day)
    return {"created_at": moment, "updated_at": moment}


async def seed(endpoint, *rows) -> None:
    async with endpoint.factory.begin() as db:
        db.add_all(rows)


def note(day: int, **fields) -> StickyNote:
    values = {"user_id": "alice", "title": f"Note {day}", "content": "text", "tags": [], "note_month": "2026-01"}
    return StickyNote(id=f"note-{day}", **at(day), **(values | fields))


def ids(page: dict) -> list[str]:
    return [item["id"] for item in page["items"]]


async def test_every_note_can_be_reached(call, endpoint, bob):
    foreign = note(90, user_id="bob")
    deleted = note(91, deleted_at=FIRST)
    await seed(endpoint, *(note(day) for day in range(35)), foreign, deleted)
    page = await call("list_recent_notes")
    assert page["total"] == 35 and ids(page) == [f"note-{day}" for day in range(34, 29, -1)]
    assert ids(await call("list_recent_notes", sort="oldest", limit=1)) == ["note-0"]
    everything = [i for offset in (0, 30) for i in ids(await call("list_recent_notes", limit=30, offset=offset))]
    assert sorted(everything) == sorted(f"note-{day}" for day in range(35))
    # Days follow the profile timezone, so the note of 20:00 UTC on 1 January belongs to 2 January.
    window = await call("list_recent_notes", created_from="2026-01-02", created_to="2026-01-03", sort="oldest")
    assert ids(window) == ["note-0", "note-1"] and window["total"] == 2
    await call("list_recent_notes", limit=31, error="invalid_arguments")
    refused = await call(
        "list_recent_notes", created_from="2026-01-03", created_to="2026-01-02", error="invalid_request"
    )
    assert refused["reason"] == "end_before_start"
    assert ids(await call("list_recent_notes", who=bob)) == ["note-90"]


async def test_notes_search_and_short_text(call, endpoint, bob, keys):
    await seed(endpoint, note(0, content=LONG), note(1, title="Dentist"), note(2, tags=["work"]))
    assert ids(await call("list_recent_notes", query="dentist")) == ["note-1"]
    assert ids(await call("list_recent_notes", query="#work")) == ["note-2"]
    short = (await call("list_recent_notes", query="xxx", max_text=100))["items"][0]["content"]
    assert short.startswith("x" * 100) and len(short) < 160
    # A shortened text must never be saved over the original.
    await call("create_note", content=short, **keys(), error="invalid_request")
    assert (await call("get_note", note_id="note-0"))["content"] == LONG
    await call("get_note", who=bob, note_id="note-0", error="not_found")
    await call("list_recent_notes", max_text=10, error="invalid_arguments")


async def test_dated_records_share_filters(call, endpoint):
    def rows(day: int, name: str):
        own = {"user_id": "alice", **at(day)}
        return (
            WishlistItem(id=f"wish-{day}", title=name, priority="high" if day else "low", **own),
            SpeakingPractice(id=f"speak-{day}", title=name, prompt="p", category="hr", **own),
            WritingPractice(id=f"write-{day}", title=name, content="c", category="general", **own),
            QAEntry(id=f"qa-{day}", question=name, current_answer="a", **own),
        )

    await seed(endpoint, *rows(0, "First"), *rows(1, "Second 100%"), *rows(2, "Third"))
    for name, prefix in (
        ("list_wishlist", "wish"),
        ("list_speaking", "speak"),
        ("list_writing", "write"),
        ("search_qa", "qa"),
    ):
        assert ids(await call(name)) == [f"{prefix}-{day}" for day in (2, 1, 0)]
        assert ids(await call(name, sort="oldest", limit=1)) == [f"{prefix}-0"]
        assert ids(await call(name, query="second")) == [f"{prefix}-1"]
        page = await call(name, created_from="2026-01-03", created_to="2026-01-03")
        assert ids(page) == [f"{prefix}-1"] and page["total"] == 1
    assert ids(await call("list_wishlist", query="%")) == ["wish-1"]
    assert ids(await call("list_wishlist", priority="low")) == ["wish-0"]


async def test_tasks_by_due_day_and_age(call, endpoint):
    due = {0: None, 1: datetime(2026, 5, 10, 12, tzinfo=timezone.utc), 2: datetime(2026, 5, 20, 12, tzinfo=timezone.utc)}
    await seed(
        endpoint,
        *(Task(id=f"task-{day}", user_id="alice", title="Plan", due_date=when, **at(day)) for day, when in due.items()),
    )
    assert ids(await call("list_tasks")) == ["task-1", "task-2", "task-0"]
    assert ids(await call("list_tasks", sort="oldest")) == ["task-0", "task-1", "task-2"]
    assert ids(await call("list_tasks", sort="newest", limit=1)) == ["task-2"]
    assert ids(await call("list_tasks", due_from="2026-05-10", due_to="2026-05-10")) == ["task-1"]
    assert ids(await call("list_tasks", has_due_date=False)) == ["task-0"]
    assert ids(await call("search_tasks", search="plan", due_from="2026-05-11")) == ["task-2"]


async def test_memory_filters(call, endpoint):
    await seed(
        endpoint,
        *(
            AiMemoryItem(
                id=f"memory-{day}",
                user_id="alice",
                memory_key=f"key {day}",
                memory_value=LONG,
                category="fact" if day else "preference",
                importance=day + 1,
                **at(day),
            )
            for day in range(3)
        ),
    )
    assert ids(await call("list_memory")) == ["memory-2", "memory-1", "memory-0"]
    assert ids(await call("list_memory", sort="oldest", limit=1)) == ["memory-0"]
    assert ids(await call("list_memory", category="preference")) == ["memory-0"]
    found = (await call("list_memory", query="key 1", max_text=100))["items"]
    assert len(found) == 1 and len(found[0]["memory_value"]) < 160


async def test_runs_and_races(call, keys):
    runs = {}
    for day, distance in ((1, 5), (2, 21), (3, 10)):
        saved = await call(
            "log_run", run_date=f"2026-03-0{day}", distance_km=distance, duration_seconds=3600, **keys()
        )
        runs[day] = saved["id"]
    assert ids(await call("list_runs")) == [runs[3], runs[2], runs[1]]
    assert ids(await call("list_runs", sort="oldest", limit=1)) == [runs[1]]
    assert ids(await call("list_runs", sort="longest", limit=1)) == [runs[2]]
    page = await call("list_runs", start="2026-03-02", end="2026-03-02")
    assert ids(page) == [runs[2]] and page["total"] == 1
    races = [
        (await call("create_race", name=f"Race {year}", race_date=f"{year}-03-01", distance_type="10k", **keys()))["id"]
        for year in (2030, 2031)
    ]
    assert ids(await call("list_races")) == races[::-1]
    assert ids(await call("list_races", upcoming_only=True, sort="oldest", limit=1)) == races[:1]
    assert ids(await call("list_races", start="2031-01-01", end="2031-12-31")) == races[1:]
    await call("list_races", start="2031-01-02", end="2031-01-01", error="invalid_request")


async def test_old_measurements_and_chosen_metrics(call, endpoint, keys):
    old = datetime(2020, 6, 1, 20, tzinfo=timezone.utc)
    await seed(
        endpoint,
        *(
            HealthMeasurement(
                id=f"weight-{n}",
                user_id="alice",
                kind="weight",
                measured_at=old + timedelta(days=n),
                values_json=json.dumps({"weight_kg": 70.0 + n}),
                source="manual",
            )
            for n in range(2)
        ),
    )
    assert (await call("list_measurements", kind="weight"))["total"] == 0
    # 20:00 UTC on 1 June is 2 June in Asia/Kolkata.
    assert ids(await call("list_measurements", kind="weight", end="2020-06-02")) == ["weight-0"]
    both = await call("list_measurements", kind="weight", end="2020-06-03", sort="oldest")
    assert ids(both) == ["weight-0", "weight-1"]
    await call("list_measurements", kind="weight", end="2020-06-03", days=366)
    await call("log_health_day", day="2026-02-01", values={"steps": 9000, "resting_hr": 55}, **keys())
    await call("log_health_day", day="2026-02-02", values={"resting_hr": 56}, **keys())
    days = (await call("list_health_days", start="2026-02-01", end="2026-02-02", metrics=["steps"]))["items"]
    assert days == [{"day": "2026-02-01", "values": {"steps": 9000}}]


async def test_finance_filters(call, endpoint, keys):
    for title, amount, day in (("Rent", 900, "2024-01-05"), ("Laptop", 5000, "2025-02-05"), ("Tea", 10, "2026-01-05")):
        await call(
            "create_expense", title=title, amount=amount, txn_date=day, expense_kind="soft", notes=LONG, **keys()
        )
        await call("create_income", title=title, amount=amount, txn_date=day, category="Other", **keys())
    for name in ("list_expenses", "list_income"):
        oldest = await call(name, period="all_time", sort="oldest", limit=1)
        assert oldest["items"][0]["title"] == "Rent" and (oldest["total"], oldest["total_amount"]) == (3, 5910)
        assert (await call(name, period="all_time", sort="largest", limit=1))["items"][0]["title"] == "Laptop"
        found = await call(name, period="all_time", query="tea")
        assert (found["total"], found["total_amount"]) == (1, 10)
    short = (await call("list_expenses", period="all_time", max_text=100, limit=1))["items"][0]["notes"]
    assert len(short) < 160
    assert (await call("get_finance_overview", period="all_time"))["expense_count"] == 3

    recurring = [
        (
            await call(
                "create_recurring_expense",
                title=title,
                amount=5,
                start_date="2090-01-01",
                day_of_month=1,
                **keys(),
            )
        )["id"]
        for title in ("Gym", "Music")
    ]
    await call("update_recurring_expense", recurring_id=recurring[0], is_active=False, **keys())
    assert (await call("list_recurring_expenses"))["total"] == 2
    assert ids(await call("list_recurring_expenses", active_only=True)) == recurring[1:]

    async with endpoint.factory.begin() as db:
        loan = await FinanceService(db).create_loan(
            "alice",
            LoanCreate(
                name="Bike",
                principal_amount=1200,
                emi_amount=100,
                start_date=date(2090, 1, 1),
                emi_start_date=date(2090, 2, 1),
                tenure_months=12,
                emi_day=1,
            ),
        )
    assert (await call("list_loan_emis", loan_id=loan.id, status="PENDING"))["total"] == 12
    assert (await call("list_loan_emis", loan_id=loan.id, status="PAID"))["total"] == 0


async def test_travel_news_and_planner_filters(call, endpoint, keys):
    def trip(day: int, start: date | None) -> TravelTrip:
        return TravelTrip(id=f"trip-{day}", user_id="alice", name=f"Trip {day}", notes=LONG, start_date=start, **at(day))

    def place(day: int) -> TravelPlace:
        return TravelPlace(id=f"place-{day}", user_id="alice", name=f"Place {day}", lat=1 + day, lng=1, **at(day))

    def article(day: int) -> NewsSavedArticle:
        url = f"https://news.example.org/{day}"
        return NewsSavedArticle(
            id=f"news-{day}", user_id="alice", title=f"Story {day}", article_url=url, saved_at=FIRST + timedelta(day)
        )

    await seed(
        endpoint,
        trip(0, None),
        trip(1, date(2025, 1, 1)),
        trip(2, date(2026, 1, 1)),
        *(make(day) for make in (place, article) for day in range(2)),
    )
    assert ids(await call("list_trips")) == ["trip-0", "trip-2", "trip-1"]
    assert ids(await call("list_trips", sort="oldest")) == ["trip-1", "trip-2", "trip-0"]
    found = (await call("list_trips", query="trip 2", max_text=100))["items"]
    assert [t["id"] for t in found] == ["trip-2"] and len(found[0]["notes"]) < 160
    assert ids(await call("list_places", sort="oldest", limit=1)) == ["place-0"]
    assert ids(await call("list_places", tag="beach")) == []
    assert ids(await call("list_saved_news")) == ["news-1", "news-0"]
    assert ids(await call("list_saved_news", sort="oldest", limit=1)) == ["news-0"]
    assert ids(await call("list_saved_news", query="story 1")) == ["news-1"]

    project = (await call("create_planner_project", name="Home", **keys()))["id"]
    folder = (await call("create_planner_folder", name="Plans", parent_id=project, **keys()))["id"]
    assert (await call("list_planner_nodes"))["total"] == 2
    assert ids(await call("list_planner_nodes", kind="folder")) == [folder]
    assert ids(await call("list_planner_nodes", parent_id=project)) == [folder]
    assert ids(await call("list_planner_nodes", query="home")) == [project]
