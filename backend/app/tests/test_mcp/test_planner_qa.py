"""Planner diagrams and Q&A through MCP."""

import pytest
from app.modules.integrations.mcp.execution import MAX_TEXT
from app.modules.integrations.mcp.tools.planner import FORMAT, MAX_DIAGRAM, UNSAFE
from app.modules.planner.schemas import PlannerContentUpdate
from app.modules.planner.service import PlannerService
from app.modules.qa.service import QAService


def shape(cell, label="Box", style="rounded=1;html=1;"):
    return (
        f'<mxCell id="{cell}" value="{label}" style="{style}" vertex="1" parent="1">'
        '<mxGeometry x="40" y="40" width="120" height="60" as="geometry"/></mxCell>'
    )


def edge(source, target):
    return f'<mxCell id="{source}-{target}" edge="1" parent="1" source="{source}" target="{target}"/>'


def page(*cells, name="page-1"):
    base = '<mxCell id="0"/><mxCell id="1" parent="0"/>'
    body = f"<mxGraphModel><root>{base}{''.join(cells)}</root></mxGraphModel>"
    return f'<diagram id="{name}" name="{name}">{body}</diagram>'


def drawing(*pages):
    return f"<mxfile>{''.join(pages)}</mxfile>"


@pytest.fixture
async def folder(call, keys):
    project = await call("create_planner_project", name="LifeOS", **keys())
    return (await call("create_planner_folder", name="Design", parent_id=project["id"], **keys()))["id"]


async def test_planner_tree(call, keys, bob, folder):
    again = await call("create_planner_project", name="lifeos", **keys(), error="conflict_refresh_before_retry")
    assert again["reason"] == "name_already_used_here"
    await call("create_planner_project", name="a/b", **keys(), error="invalid_arguments")
    empty = await call("create_planner_diagram", name="Login", parent_id=folder, **keys())
    assert "mxGraphModel" in (await call("get_planner_diagram", diagram_id=empty["id"]))["content"]
    nested = await call("create_planner_folder", name="X", parent_id=empty["id"], **keys(), error="invalid_request")
    assert nested["reason"] == "parent_must_be_a_project_or_folder"
    await call("rename_planner_node", node_id=empty["id"], name="Sign in", **keys())
    assert {n["name"] for n in (await call("list_planner_nodes"))["items"]} == {"LifeOS", "Design", "Sign in"}

    await call("get_planner_diagram", diagram_id=folder, error="invalid_request")
    await call("get_planner_diagram", who=bob, diagram_id=empty["id"], error="not_found")
    await call("create_planner_diagram", who=bob, name="X", parent_id=folder, **keys(), error="not_found")
    await call("rename_planner_node", who=bob, node_id=folder, name="X", **keys(), error="not_found")


async def test_diagram_edits_keep_what_the_user_drew(call, keys, bob, folder):
    first = drawing(page(shape("a"), shape("b"), edge("a", "b")), page(shape("c"), name="page-2"))
    made = await call("create_planner_diagram", name="Flow", parent_id=folder, content=first, **keys())
    read = await call("get_planner_diagram", diagram_id=made["id"])
    assert read["content"] == first and read["revision"] == made["revision"]

    target = dict(diagram_id=made["id"], revision=read["revision"])
    more = first.replace(shape("c"), shape("c") + shape("redis"))
    saved = await call("update_planner_diagram", **target, content=more, **keys())
    assert (await call("get_planner_diagram", diagram_id=made["id"]))["content"] == more
    # The revision read before that edit is stale now.
    await call("update_planner_diagram", **target, content=first, **keys(), error="conflict_refresh_before_retry")

    target["revision"] = saved["revision"]
    smaller = drawing(page(shape("a")))
    refused = await call("update_planner_diagram", **target, content=smaller, **keys(), error="invalid_request")
    assert refused["reason"] == "content_drops_cells_not_listed_in_removed_ids"
    removed = ["b", "a-b", "page-2", "0", "1", "c", "redis"]
    await call("update_planner_diagram", who=bob, **target, content=smaller, **keys(), error="not_found")
    await call("update_planner_diagram", **target, content=smaller, removed_ids=removed, **keys())


@pytest.mark.parametrize(
    "content, reason",
    [
        ("<mxfile><diagram>", "content_is_not_valid_xml"),
        ('<!DOCTYPE x [<!ENTITY e "boom">]><mxfile/>', "content_is_not_valid_xml"),
        ("<mxGraphModel/>", "content_needs_mxfile_with_diagram_pages"),
        ('<mxfile><diagram id="p">7VpbU9s4</diagram></mxfile>', "diagram_is_compressed_or_has_no_root"),
        (drawing(page(shape("a"), shape("a"))), "page_or_cell_id_repeated"),
        (drawing(page(shape(""))), "page_or_cell_id_missing"),
        (drawing(page(shape("a"), edge("a", "gone"))), "cell_refers_to_unknown_id"),
        (drawing(page(shape("a", "&lt;img src=x onerror=alert(1)&gt;"))), "remote_or_active_content_not_allowed"),
        (drawing(page(shape("a", "&lt;b onclick=&quot;x()&quot;&gt;"))), "remote_or_active_content_not_allowed"),
        (
            drawing(page(shape("a", style="shape=image;image=https://x.example/p.png"))),
            "remote_or_active_content_not_allowed",
        ),
    ],
)
async def test_broken_or_unsafe_diagrams_save_nothing(call, keys, folder, content, reason):
    body = dict(name="Bad", parent_id=folder, content=content)
    assert (await call("create_planner_diagram", **body, **keys(), error="invalid_request"))["reason"] == reason
    assert (await call("list_planner_nodes"))["total"] == 2


@pytest.mark.parametrize(
    "label", ["one = 1", "on time", "image of a script", "a &lt;b&gt;bold&lt;/b&gt; word", "C:/url"]
)
def test_ordinary_labels_are_allowed(label):
    assert not UNSAFE.search(label.replace("&lt;", "<").replace("&gt;", ">"))


async def test_published_example_is_valid_and_long_diagrams_stay_whole(endpoint, call, keys, folder):
    example = FORMAT[FORMAT.index("<mxfile>") : FORMAT.index("</mxfile>") + len("</mxfile>")]
    await call("create_planner_diagram", name="Example", parent_id=folder, content=example, **keys())
    cells = [shape(f"s{i}", "सेवा") for i in range(200)]
    big = drawing(page(*cells))
    assert MAX_TEXT < len(big) < MAX_DIAGRAM
    made = await call("create_planner_diagram", name="Big", parent_id=folder, content=big, **keys())
    assert (await call("get_planner_diagram", diagram_id=made["id"]))["content"] == big

    # Remote images the user added in the editor do not block later edits. Oversized diagrams are never cut.
    own = drawing(page(shape("logo", style="shape=image;image=https://x.example/p.png")))
    async with endpoint.factory.begin() as db:
        update = PlannerContentUpdate(content=own, base_revision=made["revision"])
        saved = await PlannerService(db).save_content("alice", made["id"], update)
    edited = own.replace("</root>", shape("new") + "</root>")
    edit = await call(
        "update_planner_diagram", diagram_id=made["id"], revision=saved.revision, content=edited, **keys()
    )
    async with endpoint.factory.begin() as db:
        huge = drawing(page(*(shape(f"s{i}") for i in range(400))))
        update = PlannerContentUpdate(content=huge, base_revision=edit["revision"])
        await PlannerService(db).save_content("alice", made["id"], update)
    assert len(huge) > MAX_DIAGRAM
    too_large = await call("get_planner_diagram", diagram_id=made["id"], error="invalid_request")
    assert too_large["reason"] == "diagram_too_large_open_it_in_the_app"


async def test_qa(endpoint, call, keys, bob):
    body = dict(
        question="What is Kafka?", answer="A log", type="Tech", tags=["queue"], links=["https://kafka.apache.org"]
    )
    entry = await call("create_qa_entry", **body, **keys())
    found = await call(
        "create_qa_entry", **{**body, "question": "what is kafka?"}, **keys(), error="possible_duplicate"
    )
    assert found["candidate_ids"] == [entry["id"]]
    bad = await call(
        "create_qa_entry", question="Q", answer="A", links=["ftp://x"], **keys(), error="invalid_arguments"
    )
    assert bad["fields"] == ["links"]
    await call("update_qa_entry", entry_id=entry["id"], answer="A distributed log", **keys())
    detail = await call("get_qa_entry", entry_id=entry["id"])
    assert detail["current_answer"] == "A distributed log" and detail["tags"] == ["queue"] and detail["type"] == "Tech"
    async with endpoint.factory() as db:
        versions = await QAService(db).list_versions("alice", entry["id"])
    assert [v.answer for v in versions] == ["A distributed log", "A log"]
    listed = await call("search_qa", query="distributed", type="Tech", tag="queue")
    assert listed["total"] == 1 and "current_answer" not in listed["items"][0]
    assert "Tech" in (await call("list_qa_types"))["types"]
    await call("get_qa_entry", who=bob, entry_id=entry["id"], error="not_found")
    await call("update_qa_entry", who=bob, entry_id=entry["id"], answer="x", **keys(), error="not_found")


async def test_deep_personal_qa(call, keys, bob):
    plain = await call("create_qa_entry", question="Plain?", answer="A", **keys())
    deep = await call("create_qa_entry", question="Private?", answer="B", is_deep_personal=True, **keys())
    await call("create_qa_entry", question="private?", answer="C", **keys(), error="possible_duplicate")
    marks = {row["id"]: row["is_deep_personal"] for row in (await call("search_qa"))["items"]}
    assert marks == {plain["id"]: False, deep["id"]: True}
    assert (await call("search_qa", is_deep_personal=True))["items"][0]["id"] == deep["id"]
    assert (await call("get_qa_entry", entry_id=deep["id"]))["current_answer"] == "B"

    # An ordinary edit keeps the mark. It changes only when asked.
    await call("update_qa_entry", entry_id=deep["id"], answer="C", **keys())
    assert (await call("get_qa_entry", entry_id=deep["id"]))["is_deep_personal"]
    await call("update_qa_entry", entry_id=deep["id"], is_deep_personal=False, **keys())
    assert (await call("search_qa", is_deep_personal=True))["total"] == 0
    await call("get_qa_entry", who=bob, entry_id=deep["id"], error="not_found")
