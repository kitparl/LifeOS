"""Running, health, wishlist, communication, DSA, news, travel and finance through MCP."""

from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from app.core.timezone import utc_now
from app.modules.calendar.models import CalendarEvent
from app.modules.communication.models import WritingEvaluation, WritingPractice
from app.modules.communication.vocabulary import sequencing
from app.modules.communication.vocabulary.models import Vocabulary, VocabularyCollection, VocabularySet
from app.modules.dsa.models import DsaPattern, DsaProblem, DsaTestCase
from app.modules.dsa.schemas import NoteWrite
from app.modules.dsa.service import DsaNoteService
from app.modules.finance.models import FinanceTransaction
from app.modules.finance.schemas import LoanCreate
from app.modules.finance.service import FinanceService
from app.modules.health.models import HealthDay
from app.modules.integrations.mcp.auth import Principal
from app.modules.integrations.mcp.config import Grant
from app.modules.news.models import NewsSavedArticle
from app.modules.running.models import Run
from sqlalchemy import func, select

NEW_DOMAINS = ("running", "health", "communication", "dsa", "news", "travel", "finance")


@pytest.fixture
def keys():
    """Fresh operation keys, as a client would send."""
    numbers = iter(range(1000))
    return lambda: {"idempotency_key": f"operation-{next(numbers)}"}


@pytest.fixture
def bob(actor):
    grant = Grant(
        user_id="bob",
        client_id="bob",
        key_sha256="b" * 64,
        expires_at=utc_now() + timedelta(days=1),
        scopes=actor.scopes,
    )
    return Principal(grant, grant.scopes)


async def test_runs(endpoint, call, keys, bob):
    missing = await call("log_run", run_date="2026-12-01", distance_km=5, **keys(), error="invalid_arguments")
    assert missing["fields"] == ["duration_seconds"]
    run = await call("log_run", run_date="2026-12-01", distance_km=5, duration_seconds=1950, shoe="Daily", **keys())
    again = dict(run_date="2026-12-01", distance_km=3, duration_seconds=1200)
    found = await call("log_run", **again, **keys(), error="possible_duplicate")
    assert found["candidate_ids"] == [run["id"]]
    await call("log_run", **again, distinct_from=[run["id"]], **keys())

    await call("update_run", run_id=run["id"], notes="Easy", weather=None, **keys())
    saved = await call("get_run", run_id=run["id"])
    assert (saved["notes"], saved["pace_min_per_km"], saved["shoe"]) == ("Easy", 6.5, "Daily")
    assert (await call("list_runs"))["total"] == 2 and (await call("list_runs", shoe="Daily"))["total"] == 1
    assert (await call("get_running_summary"))["total_km"] == 8
    await call("update_run", run_id=run["id"], **keys(), error="invalid_request")
    cleared = await call("update_run", run_id=run["id"], distance_km=None, **keys(), error="invalid_request")
    assert cleared["reason"] == "field_cannot_be_cleared"

    async with endpoint.factory.begin() as db:
        (await db.get(Run, run["id"])).activity_id = "watch"
    locked = await call("update_run", run_id=run["id"], distance_km=9, **keys(), error="invalid_request")
    assert locked["reason"] == "synced_field_is_read_only" and locked["fields"] == ["distance_km"]
    await call("update_run", run_id=run["id"], notes="Synced", **keys())

    assert (await call("list_runs", who=bob))["total"] == 0
    await call("get_run", who=bob, run_id=run["id"], error="not_found")
    await call("update_run", who=bob, run_id=run["id"], notes="x", **keys(), error="not_found")


async def test_races(call, keys, bob):
    body = dict(name="City Half", race_date="2027-01-17", distance_type="half_marathon")
    race = await call("create_race", **body, registered=True, **keys())
    await call("create_race", **body, **keys(), error="possible_duplicate")
    await call("create_race", **{**body, "distance_type": "other"}, **keys(), error="invalid_request")
    await call("update_race", race_id=race["id"], finish_time_seconds=7200, **keys())
    row = (await call("list_races"))["items"][0]
    assert row["attended"] and row["registered"] and "photos" not in row
    await call("update_race", who=bob, race_id=race["id"], medal=True, **keys(), error="not_found")


async def test_health(endpoint, call, keys, bob):
    today = date.fromisoformat((await call("get_local_time"))["today"])
    async with endpoint.factory.begin() as db:
        db.add(HealthDay(user_id="alice", date=today, source="garmin", steps=4000, resting_hr=52))
    saved = await call("log_health_day", day="today", values={"steps": 9000}, **keys())
    assert saved["values"] == {"steps": 9000, "resting_hr": 52}
    assert (await call("get_health_today"))["is_today"]
    days = await call("list_health_days", start=str(today - timedelta(days=30)), end=str(today))
    assert days["items"] == [{"day": str(today), "values": {"steps": 9000, "resting_hr": 52}}]
    for start in (today - timedelta(days=31), today + timedelta(days=1)):
        await call("list_health_days", start=str(start), end=str(today), error="invalid_request")
    trend = await call("get_health_trend", metric="steps", range="7d")
    assert trend["average"] == 9000 and len(trend["points"]) == 1
    bad = await call("log_health_day", day="today", values={"steps": -1}, **keys(), error="invalid_request")
    assert (bad["reason"], bad["fields"]) == ("value_out_of_range", ["steps"])
    await call("log_health_day", day="tomorrow", values={"steps": 1}, **keys(), error="invalid_request")
    await call("log_health_day", day="today", values={"mood": 1}, **keys(), error="invalid_arguments")

    pressure = await call("log_measurement", kind="blood_pressure", systolic=121, diastolic=79, pulse=64, **keys())
    assert pressure["values"] == {"systolic": 121, "diastolic": 79, "pulse": 64}
    incomplete = await call("log_measurement", kind="blood_pressure", systolic=121, **keys(), error="invalid_request")
    assert (incomplete["reason"], incomplete["fields"]) == ("value_required", ["diastolic"])
    for wrong in (
        dict(kind="weight", systolic=121),
        dict(kind="body_comp"),
        dict(kind="weight", weight_kg=70, measured_at="2999-01-01T08:00:00+05:30"),
    ):
        await call("log_measurement", **wrong, **keys(), error="invalid_request")
    await call("log_measurement", kind="weight", weight_kg=7000, **keys(), error="invalid_arguments")
    assert (await call("list_measurements", kind="blood_pressure"))["items"][0]["id"] == pressure["id"]
    assert (await call("list_measurements", kind="weight"))["total"] == 0
    assert (await call("list_measurements", who=bob, kind="blood_pressure"))["total"] == 0


async def test_wishlist(call, keys, bob):
    item = await call("create_wishlist_item", title="Ladakh ride", notes="June", **keys())
    await call("create_wishlist_item", title=" ladakh RIDE", **keys(), error="possible_duplicate")
    await call("update_wishlist_item", item_id=item["id"], status="completed", achieved_date="2026-12-01", **keys())
    detail = await call("get_wishlist_item", item_id=item["id"])
    assert (detail["status"], detail["achieved_date"], detail["notes"]) == ("completed", "2026-12-01", "June")
    assert (await call("list_wishlist", status="incomplete"))["total"] == 0
    assert (await call("list_wishlist", status="completed"))["total"] == 1
    await call("get_wishlist_item", who=bob, item_id=item["id"], error="not_found")
    await call("update_wishlist_item", who=bob, item_id=item["id"], title="x", **keys(), error="not_found")


async def test_speaking_and_writing(endpoint, call, keys, bob):
    body = dict(
        title="Introduction", prompt="Tell me about yourself", response="I am engineer", notes="Say: an engineer"
    )
    item = await call("create_speaking", **body, **keys())
    await call("update_speaking", speaking_id=item["id"], notes="Score 7/10", **keys())
    saved = await call("get_speaking", speaking_id=item["id"])
    assert (saved["response"], saved["notes"]) == ("I am engineer", "Score 7/10")
    assert "response" not in (await call("list_speaking", category="hr"))["items"][0]
    await call("get_speaking", who=bob, speaking_id=item["id"], error="not_found")

    async with endpoint.factory.begin() as db:
        db.add(WritingPractice(id="essay", user_id="alice", title="Essay", content="Full text"))
    assert (await call("list_writing"))["items"][0]["id"] == "essay"
    assert (await call("get_writing", writing_id="essay"))["feedback"] is None
    async with endpoint.factory.begin() as db:
        versions = dict.fromkeys(("prompt_version", "rubric_version", "evaluation_version"), "1")
        db.add(
            WritingEvaluation(
                user_id="alice",
                writing_id="essay",
                evaluation_key="k",
                provider="p",
                model="m",
                overall_score=72,
                **versions,
            )
        )
    essay = await call("get_writing", writing_id="essay")
    assert essay["content"] == "Full text" and essay["feedback"]["overall_score"] == 72
    await call("get_writing", who=bob, writing_id="essay", error="not_found")


async def test_vocabulary(endpoint, call, keys):
    async with endpoint.factory.begin() as db:
        collection = VocabularyCollection(name="Test", language="en", version="1", status="active")
        db.add(collection)
        await db.flush()
        for i in range(1, 16):
            db.add(
                Vocabulary(
                    id=f"v{i}",
                    collection_id=collection.id,
                    sequence_number=i,
                    term=f"word-{i}",
                    type="WORD",
                    level="A2",
                    part_of_speech="noun",
                    simple_meaning="meaning",
                    example="example",
                    commonness="common",
                    formality="neutral",
                    learning_priority="medium",
                )
            )
    # Reading never opens a set by itself.
    words = await call("get_daily_words")
    assert words["new_set_available"] and words["words"] == []
    async with endpoint.factory() as db:
        assert await db.scalar(select(func.count()).select_from(VocabularySet)) == 0

    opened = await call("start_daily_words", **keys())
    assert len(opened["words"]) == 10 and not opened["learned"]
    assert (await call("accept_daily_words", set_id=opened["id"], **keys()))["learned"]
    words = await call("get_daily_words")
    assert words["learned"] and not words["new_set_available"]
    with patch.object(sequencing, "ist_today", return_value=sequencing.ist_today() + timedelta(days=1)):
        assert (await call("get_daily_words"))["new_set_available"]
        assert (await call("start_daily_words", **keys()))["id"] != opened["id"]
    assert (await call("search_vocabulary", query="word-1"))["total"] == 7
    assert (await call("get_vocabulary_word", vocabulary_id="v1"))["vocabulary"]["term"] == "word-1"


async def test_dsa(endpoint, call, bob):
    async with endpoint.factory.begin() as db:
        db.add(DsaPattern(id="p", slug="two-pointers", number=1, name="Two Pointers", week=1, display_order=1))
        await db.flush()
        db.add(
            DsaProblem(
                id="q",
                pattern_id="p",
                slug="pair-sum",
                title="Pair Sum",
                difficulty="easy",
                status="published",
                statement="Find the pair.",
                display_order=1,
            )
        )
        await db.flush()
        for position, sample in enumerate((True, False)):
            case = dict(
                input={"n": position}, expected=position, is_sample=sample, kind="example" if sample else "random"
            )
            db.add(DsaTestCase(problem_id="q", position=position, **case))
        notes = DsaNoteService(db)
        await notes.save_problem_note("alice", "pair-sum", NoteWrite(content="Sort first"))
        await notes.save_pattern_note("alice", "two-pointers", NoteWrite(content="Move inward"))
    assert (await call("list_dsa_patterns"))["items"][0]["total"] == 1
    pattern = await call("get_dsa_pattern", slug="two-pointers")
    assert pattern["note"]["content"] == "Move inward" and pattern["problems"][0]["slug"] == "pair-sum"
    problem = await call("get_dsa_problem", slug="pair-sum")
    assert problem["note"]["content"] == "Sort first"
    assert [case["input"] for case in problem["samples"]] == [{"n": 0}]  # hidden tests stay hidden
    assert (await call("get_dsa_problem", who=bob, slug="pair-sum"))["note"]["content"] == ""
    await call("get_dsa_problem", slug="unknown", error="not_found")


async def test_news(endpoint, call, fake_news):
    headlines = await call("get_news", category="india", limit=5)
    assert fake_news.params()["country"] == "IN" and headlines["items"][0]["url"]
    assert (await call("get_news_article", url=headlines["items"][0]["url"]))["excerpt"][0] == "First paragraph."
    await call("get_news", category="ai", query="cricket", error="invalid_request")
    await call("get_news_article", url="file:///etc/passwd", error="invalid_request")

    old = utc_now() - timedelta(days=4000)
    async with endpoint.factory.begin() as db:
        for name, archived in (("kept", None), ("archived", old)):
            url = f"https://example.org/{name}"
            db.add(NewsSavedArticle(user_id="alice", article_url=url, title=name, saved_at=old, archived_at=archived))
    assert [a["title"] for a in (await call("list_saved_news"))["items"]] == ["kept"]
    async with endpoint.factory() as db:  # a read must not run the retention cleanup
        assert await db.scalar(select(func.count()).select_from(NewsSavedArticle)) == 2

    fake_news.status = 503
    await call("get_news", query="something new", error="provider_unavailable")


async def test_trip_planning(endpoint, call, keys, bob):
    dates = dict(start_date="2027-03-05", end_date="2027-03-07")
    trip = await call("create_trip", name="Jaipur", **dates, **keys())
    assert trip["status"] == "draft" and [d["day_date"] for d in trip["days"]] == [
        "2027-03-05",
        "2027-03-06",
        "2027-03-07",
    ]
    await call("create_trip", name="jaipur", **keys(), error="possible_duplicate")
    await call(
        "create_trip",
        name="Backwards",
        start_date="2027-03-07",
        end_date="2027-03-05",
        **keys(),
        error="invalid_request",
    )

    fort = dict(name="Amber Fort", lat=26.9855, lng=75.8513, city="Jaipur", country="India")
    stops = [dict(title="Amber Fort", start_time="09:00", end_time="12:00", place=fort), dict(title="Lunch")]
    plan = dict(trip_id=trip["id"], day_id=trip["days"][0]["id"], title="Forts")
    day = (await call("plan_trip_day", **plan, stops=stops, **keys()))["day"]
    assert day["title"] == "Forts" and [i["title"] for i in day["items"]] == ["Amber Fort", "Lunch"]
    place_id = day["items"][0]["place_id"]
    # The same spot is reused, and a day can be added past the planned dates.
    extra = await call("plan_trip_day", trip_id=trip["id"], stops=[dict(title="Again", place=fort)], **keys())
    assert extra["day"]["items"][0]["place_id"] == place_id and extra["day"]["day_date"] == "2027-03-08"
    same = await call("save_place", **fort, **keys())
    assert same["already_saved"] and same["id"] == place_id
    assert not (await call("save_place", name="Hampi", lat=15.335, lng=76.46, **keys()))["already_saved"]
    assert (await call("list_places", query="hampi"))["total"] == 1

    # One bad stop saves nothing from the call.
    both = dict(title="Both", place=fort, place_id=place_id)
    await call("plan_trip_day", **plan, stops=[dict(title="Fine"), both], **keys(), error="invalid_request")
    unknown = [dict(title="Fine"), dict(title="Unknown", place_id="missing")]
    await call("plan_trip_day", **plan, stops=unknown, **keys(), error="invalid_request")
    offset = [dict(title="Offset", start_time="09:00+05:30")]
    await call("plan_trip_day", **plan, stops=offset, **keys(), error="invalid_arguments")

    await call("update_trip_stop", trip_id=trip["id"], item_id=day["items"][1]["id"], start_time="13:00", **keys())
    whole = await call("get_trip", trip_id=trip["id"])
    assert len(whole["days"]) == 4 and whole["days"][0]["items"][1]["start_time"] == "13:00:00"
    assert len(whole["days"][0]["items"]) == 2
    assert (await call("get_trip", trip_id=trip["id"], day_index=1))["places"] == []
    moved = await call("update_trip", trip_id=trip["id"], start_date="2027-03-06", end_date="2027-03-08", **keys())
    assert moved["days"][0]["day_date"] == "2027-03-06"
    await call("update_trip", trip_id=trip["id"], end_date="2027-01-01", **keys(), error="invalid_request")
    assert (await call("list_trips", status="draft"))["total"] == 1
    async with endpoint.factory() as db:  # only a trip confirmed in the app reaches the calendar
        assert await db.scalar(select(func.count()).select_from(CalendarEvent)) == 0

    await call("get_trip", who=bob, trip_id=trip["id"], error="not_found")
    await call("plan_trip_day", who=bob, **plan, **keys(), error="not_found")
    await call("plan_trip_day", who=bob, trip_id=trip["id"], title="x", **keys(), error="not_found")


async def test_expenses_income_and_budgets(call, keys, bob):
    lunch = dict(title="Lunch", amount=250, txn_date="today", category="Food")
    missing = await call("create_expense", **lunch, **keys(), error="invalid_arguments")
    assert missing["fields"] == ["expense_kind"]
    expense = await call("create_expense", **lunch, expense_kind="soft", **keys())
    found = await call(
        "create_expense", **{**lunch, "title": "Cafe"}, expense_kind="soft", **keys(), error="possible_duplicate"
    )
    assert found["candidate_ids"] == [expense["id"]]
    await call("update_expense", expense_id=expense["id"], amount=300, **keys())
    listed = await call("list_expenses", category="Food", expense_kind="soft")
    assert listed["total_amount"] == 300 and listed["items"][0]["title"] == "Lunch"

    income = await call("create_income", title="Salary", amount=1000, txn_date="today", category="Salary", **keys())
    await call("update_income", income_id=income["id"], notes="December", **keys())
    assert (await call("list_income"))["items"][0]["notes"] == "December"
    overview = await call("get_finance_overview")
    assert (overview["total_income"], overview["total_expenses"]) == (1000, 300)
    assert overview["categories"] == [{"category": "Food", "amount": 300}]
    for period in (dict(period="custom"), dict(start="2026-01-01", end="2026-01-31")):
        await call("get_finance_overview", **period, error="invalid_request")
    past = dict(period="custom", start="2020-01-01", end="2020-01-31")
    assert (await call("list_expenses", **past))["total"] == 0 and (await call("list_income", **past))["total"] == 0

    budget = await call("set_budget", category="Food", monthly_limit=5000, **keys())
    assert (await call("set_budget", category="Food", monthly_limit=6000, **keys()))["id"] == budget["id"]
    assert [b["monthly_limit"] for b in (await call("list_budgets"))["items"]] == [6000]
    assert "Food" in (await call("list_finance_categories"))["expense"]

    await call("update_expense", who=bob, expense_id=expense["id"], amount=1, **keys(), error="not_found")
    await call("update_income", who=bob, income_id=income["id"], amount=1, **keys(), error="not_found")
    assert (await call("list_expenses", who=bob))["total"] == 0


async def test_recurring_expenses(endpoint, call, keys, bob):
    today = datetime.now(timezone.utc).date()
    start = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    rent = await call(
        "create_recurring_expense", title="Rent", amount=900, start_date=str(start), day_of_month=1, **keys()
    )
    async with endpoint.factory() as db:  # last month and this month are due at once
        assert await db.scalar(select(func.count()).select_from(FinanceTransaction)) == 2
    body = dict(title="rent", amount=900, start_date=str(today), day_of_month=1)
    await call("create_recurring_expense", **body, **keys(), error="possible_duplicate")
    await call(
        "create_recurring_expense", **{**body, "title": "Gym"}, end_date="2020-01-01", **keys(), error="invalid_request"
    )
    assert (await call("list_upcoming_payments", days=40))["items"][0]["source"] == "recurring"
    await call("update_recurring_expense", recurring_id=rent["id"], is_active=False, **keys())
    assert not (await call("list_recurring_expenses"))["items"][0]["is_active"]
    assert (await call("list_upcoming_payments", days=40))["total"] == 0
    await call("update_recurring_expense", who=bob, recurring_id=rent["id"], amount=1, **keys(), error="not_found")


async def test_loans_are_read_only(endpoint, registry, call, keys, bob):
    today = datetime.now(timezone.utc).date()
    start = today.replace(day=1)
    async with endpoint.factory.begin() as db:
        data = LoanCreate(
            name="Car", principal_amount=1200, emi_amount=100, start_date=start, emi_start_date=start, tenure_months=12
        )
        loan = await FinanceService(db).create_loan("alice", data)
    loans = await call("list_loans", status="ACTIVE")
    assert loans["items"][0]["name"] == "Car" and loans["monthly_emi_total"] == 100
    assert (await call("list_loan_emis", loan_id=loan.id))["total"] == 12
    await call("list_loan_emis", who=bob, loan_id=loan.id, error="not_found")
    emi = next(e for e in (await call("list_expenses"))["items"] if e["loan_emi_id"])
    refused = await call("update_expense", expense_id=emi["id"], amount=1, **keys(), error="invalid_request")
    assert refused["reason"] == "loan_expense_is_read_only"
    assert not [n for n, c in registry.tools.items() if c.writes and ("loan" in n or "emi" in n.split("_"))]


def test_new_domains_are_opt_in_and_never_delete(registry, actor):
    for domain in NEW_DOMAINS:
        caps = [c for c in registry.tools.values() if c.domain == domain]
        assert caps and all(c.scopes <= {f"{domain}:read", f"{domain}:write"} for c in caps)
        assert not [c.tool.name for c in caps if "delete" in c.tool.name or c.risk == "destructive"]


async def test_each_new_domain_needs_its_own_scope(endpoint, call, actor):
    limited = Principal(actor.grant, frozenset({"context:read", "tasks:read", "calendar:read"}))
    allowed = endpoint.registry.allowed(endpoint.policy, limited)
    assert not [n for n in allowed if endpoint.registry.tools[n].domain in NEW_DOMAINS]
    for name in (
        "list_runs",
        "get_health_today",
        "list_speaking",
        "list_dsa_patterns",
        "get_news",
        "list_trips",
        "list_loans",
    ):
        await call(name, who=limited, error="forbidden")
