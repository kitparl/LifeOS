import pytest


async def _headers(client, username="goaluser"):
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "password123",
            "display_name": "Goal User",
        },
    )
    assert reg.status_code == 201, reg.text
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


async def _goal(client, headers, **extra):
    res = await client.post("/api/v1/goals", headers=headers, json={"title": "Learn DSA", **extra})
    assert res.status_code == 201
    return res.json()


async def _add_item(client, headers, goal_id, title="Arrays", **extra):
    res = await client.post(f"/api/v1/goals/{goal_id}/items", headers=headers, json={"title": title, **extra})
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_goal_crud_and_progress(client):
    headers = await _headers(client)
    goal = await _goal(client, headers, description="Interview prep")
    assert goal["status"] == "active"
    assert goal["progress"] == {"done": 0, "total": 0}

    await _add_item(client, headers, goal["id"], "Arrays")
    body = await _add_item(client, headers, goal["id"], "Trees")
    assert [i["title"] for i in body["items"]] == ["Arrays", "Trees"]

    first = body["items"][0]["id"]
    ticked = await client.patch(f"/api/v1/goals/{goal['id']}/items/{first}", headers=headers, json={"is_done": True})
    assert ticked.json()["progress"] == {"done": 1, "total": 2}
    assert ticked.json()["items"][0]["done_at"] is not None

    unticked = await client.patch(f"/api/v1/goals/{goal['id']}/items/{first}", headers=headers, json={"is_done": False})
    assert unticked.json()["progress"]["done"] == 0
    assert unticked.json()["items"][0]["done_at"] is None

    listing = await client.get("/api/v1/goals", headers=headers)
    assert listing.json()[0]["progress"]["total"] == 2

    assert (await client.delete(f"/api/v1/goals/{goal['id']}", headers=headers)).status_code == 204
    assert (await client.get(f"/api/v1/goals/{goal['id']}", headers=headers)).status_code == 404


@pytest.mark.asyncio
async def test_goals_are_isolated_per_user(client):
    owner = await _headers(client, "goalowner")
    other = await _headers(client, "goalintruder")
    goal = await _goal(client, owner)

    assert (await client.get(f"/api/v1/goals/{goal['id']}", headers=other)).status_code == 404
    assert (await client.patch(f"/api/v1/goals/{goal['id']}", headers=other, json={"title": "x"})).status_code == 404
    assert (await client.get("/api/v1/goals", headers=other)).json() == []


@pytest.mark.asyncio
async def test_item_delete_and_reorder(client):
    headers = await _headers(client)
    goal = await _goal(client, headers)
    await _add_item(client, headers, goal["id"], "A")
    await _add_item(client, headers, goal["id"], "B")
    body = await _add_item(client, headers, goal["id"], "C")
    a, b, c = (i["id"] for i in body["items"])

    reordered = await client.post(
        f"/api/v1/goals/{goal['id']}/items/reorder", headers=headers, json={"item_ids": [c, a, b]}
    )
    assert [i["title"] for i in reordered.json()["items"]] == ["C", "A", "B"]

    partial = await client.post(f"/api/v1/goals/{goal['id']}/items/reorder", headers=headers, json={"item_ids": [a]})
    assert partial.status_code == 400

    removed = await client.delete(f"/api/v1/goals/{goal['id']}/items/{a}", headers=headers)
    assert [i["title"] for i in removed.json()["items"]] == ["C", "B"]


@pytest.mark.asyncio
async def test_item_reward_claim_rules(client):
    headers = await _headers(client)
    goal = await _goal(client, headers)
    body = await _add_item(client, headers, goal["id"], "Arrays", reward_title="Coffee")
    item_id = body["items"][0]["id"]
    url = f"/api/v1/goals/{goal['id']}/items/{item_id}"

    early = await client.patch(url, headers=headers, json={"reward_claimed": True})
    assert early.status_code == 400

    await client.patch(url, headers=headers, json={"is_done": True})
    claimed = await client.patch(url, headers=headers, json={"reward_claimed": True})
    assert claimed.json()["items"][0]["reward_claimed_at"] is not None

    undone = await client.patch(url, headers=headers, json={"is_done": False})
    assert undone.json()["items"][0]["reward_claimed_at"] is None

    no_reward = await _add_item(client, headers, goal["id"], "Trees")
    plain_url = f"{url.rsplit('/', 1)[0]}/{no_reward['items'][1]['id']}"
    await client.patch(plain_url, headers=headers, json={"is_done": True})
    assert (await client.patch(plain_url, headers=headers, json={"reward_claimed": True})).status_code == 400


@pytest.mark.asyncio
async def test_goal_reward_is_optional_and_claimable_after_completion(client):
    headers = await _headers(client)
    plain = await _goal(client, headers)
    assert plain["reward_title"] is None

    goal = await _goal(client, headers, reward_title="New keyboard", reward_notes="Treat")
    url = f"/api/v1/goals/{goal['id']}"
    assert (await client.patch(url, headers=headers, json={"reward_claimed": True})).status_code == 400

    done = await client.patch(url, headers=headers, json={"status": "completed"})
    assert done.json()["completed_at"] is not None
    claimed = await client.patch(url, headers=headers, json={"reward_claimed": True})
    assert claimed.json()["reward_claimed_at"] is not None

    reopened = await client.patch(url, headers=headers, json={"status": "active"})
    assert reopened.json()["completed_at"] is None
    assert reopened.json()["reward_claimed_at"] is None


@pytest.mark.asyncio
async def test_link_habit_and_routine(client):
    headers = await _headers(client)
    goal = await _goal(client, headers)
    habit = (await client.post("/api/v1/habits", headers=headers, json={"name": "Solve 1 problem"})).json()
    routine = (
        await client.post(
            "/api/v1/routines",
            headers=headers,
            json={
                "name": "Weekday",
                "start_date": "2026-01-01",
                "blocks": [{"title": "DSA", "start_time": "08:00:00", "end_time": "10:00:00", "area": "dsa"}],
            },
        )
    ).json()
    base = f"/api/v1/goals/{goal['id']}"

    linked = await client.put(f"{base}/habits/{habit['id']}", headers=headers)
    assert [h["id"] for h in linked.json()["habits"]] == [habit["id"]]
    again = await client.put(f"{base}/habits/{habit['id']}", headers=headers)
    assert len(again.json()["habits"]) == 1
    linked = await client.put(f"{base}/routines/{routine['id']}", headers=headers)
    assert [r["id"] for r in linked.json()["routines"]] == [routine["id"]]

    by_habit = await client.get(f"/api/v1/goals?habit_id={habit['id']}", headers=headers)
    by_routine = await client.get(f"/api/v1/goals?routine_id={routine['id']}", headers=headers)
    assert [g["id"] for g in by_habit.json()] == [goal["id"]] == [g["id"] for g in by_routine.json()]
    assert (await client.get("/api/v1/goals?habit_id=nope", headers=headers)).json() == []

    unlinked = await client.delete(f"{base}/habits/{habit['id']}", headers=headers)
    assert unlinked.json()["habits"] == []
    unlinked = await client.delete(f"{base}/routines/{routine['id']}", headers=headers)
    assert unlinked.json()["routines"] == []

    # Deleting a goal leaves linked habits and routines untouched.
    await client.put(f"{base}/habits/{habit['id']}", headers=headers)
    await client.delete(base, headers=headers)
    assert (await client.get(f"/api/v1/habits/{habit['id']}", headers=headers)).status_code == 200


@pytest.mark.asyncio
async def test_cannot_link_another_users_habit(client):
    owner = await _headers(client, "goalowner")
    other = await _headers(client, "goalother")
    goal = await _goal(client, owner)
    habit = (await client.post("/api/v1/habits", headers=other, json={"name": "Private"})).json()

    res = await client.put(f"/api/v1/goals/{goal['id']}/habits/{habit['id']}", headers=owner)
    assert res.status_code == 404


def test_goal_tables_survive_startup_cleanup():
    """Startup drops tables of removed modules (incl. the old `goals`); ours must never share a name."""
    from app.core.database import Base
    from app.core.migrations import _TABLES_TO_DROP
    from app.modules.goals import models  # noqa: F401

    assert not set(Base.metadata.tables) & set(_TABLES_TO_DROP)
