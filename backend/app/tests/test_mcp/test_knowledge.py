"""Knowledge Notes through MCP."""

from urllib.parse import urlsplit

from app.modules.integrations.mcp.auth import Principal

PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 32


async def build(call, keys, content=""):
    subject = (await call("create_knowledge_subject", title="Systems", **keys()))["id"]
    chapter = (await call("create_knowledge_chapter", subject_id=subject, title="Caches", **keys()))["id"]
    section = await call("create_knowledge_section", chapter_id=chapter, title="LRU", content=content, **keys())
    return subject, chapter, section["id"]


async def send(client, link, content, expected=200):
    reply = await client.put(
        "/api/v1/knowledge-notes/upload", content=content, headers={"Authorization": link["authorization"]}
    )
    assert reply.status_code == expected, reply.text
    return reply.json()


async def test_bots_build_read_and_edit_notes(call, keys, bob):
    subject, chapter, section = await build(call, keys, "First line")
    target = {"section_id": section}

    assert (await call("list_knowledge_subjects"))["items"][0]["section_count"] == 1
    outline = await call("get_knowledge_subject", subject_id=subject)
    assert outline["chapters"][0]["sections"][0] == {
        "id": section, "title": "LRU", "order_index": 1, "revision": 1, "closed": False,
    }
    await call("update_knowledge_subject", subject_id=subject, description="Notes", icon="S", **keys())
    await call("update_knowledge_chapter", chapter_id=chapter, title="Caching", closed=True, **keys())

    await call("update_knowledge_section", **target, base_revision=1, append="Second", **keys())
    await call("update_knowledge_section", **target, base_revision=2, old_text="First", new_text="Top", **keys())
    read = await call("get_knowledge_section", **target)
    assert (read["content"], read["revision"]) == ("Top line\n\nSecond", 3)
    await call("update_knowledge_section", **target, base_revision=1, content="stale", **keys(),
               error="conflict_refresh_before_retry")
    for edit in ({"content": "a", "append": "b"}, {"old_text": "Top"}, {"old_text": "zzz", "new_text": "a"}, {}):
        await call("update_knowledge_section", **target, base_revision=3, **edit, **keys(), error="invalid_request")

    other = (await call("create_knowledge_chapter", subject_id=subject, title="Queues", **keys()))["id"]
    await call("update_knowledge_section", **target, base_revision=3, chapter_id=other, order_index=5, **keys())
    assert (await call("get_knowledge_section", **target))["chapter_id"] == other

    await call("set_knowledge_section_archived", **target, archived=True, **keys())
    assert (await call("get_knowledge_subject", subject_id=subject))["archived_sections"][0]["id"] == section
    await call("update_knowledge_section", **target, base_revision=3, append="x", **keys(), error="invalid_request")
    await call("set_knowledge_section_archived", **target, archived=False, **keys())
    assert (await call("get_knowledge_section", **target))["archived"] is False

    for name, arguments in (("get_knowledge_section", target), ("get_knowledge_subject", {"subject_id": subject})):
        await call(name, who=bob, **arguments, error="not_found")
    await call("create_knowledge_section", who=bob, chapter_id=chapter, title="x", **keys(), error="not_found")
    assert (await call("list_knowledge_subjects", who=bob))["total"] == 0


async def test_duplicates_and_long_text(call, keys):
    subject, chapter, section = await build(call, keys)
    await call("create_knowledge_subject", title=" systems ", **keys(), error="possible_duplicate")
    await call("create_knowledge_chapter", subject_id=subject, title="CACHES", **keys(), error="possible_duplicate")
    found = await call("create_knowledge_section", chapter_id=chapter, title="lru", **keys(),
                       error="possible_duplicate")
    assert found["candidate_ids"] == [section]

    long = "अ" * 16000
    await call("update_knowledge_section", section_id=section, base_revision=1, content=long, **keys())
    await call("update_knowledge_section", section_id=section, base_revision=2, append="end", **keys())
    first = await call("get_knowledge_section", section_id=section)
    assert (first["content"], first["next_offset"], first["content_length"]) == (long, 16000, 16005)
    rest = await call("get_knowledge_section", section_id=section, offset=first["next_offset"])
    assert (rest["content"], rest["next_offset"]) == ("\n\nend", None)


async def test_bot_adds_and_fetches_files(call, keys, client, isolated_uploads, bob):
    _, _, section = await build(call, keys, "Intro")
    target = {"section_id": section}
    operation = keys()
    link = await call("create_knowledge_upload_link", **target, filename="shot[1].png", **operation)
    assert link["upload_url"].endswith("/api/v1/knowledge-notes/upload") and link["authorization"] in link["command"]

    stored = await send(client, link, PNG)
    assert await send(client, link, PNG) == stored
    await send(client, link, PNG + b"other", 409)
    again = await call("create_knowledge_upload_link", **target, filename="shot[1].png", **operation)
    assert again["replayed"] and again["authorization"] == link["authorization"]

    attached = await call("create_knowledge_upload_link", **target, filename="notes.txt", inline=False, **keys())
    await send(client, attached, b"plain notes")
    read = await call("get_knowledge_section", **target)
    assert read["content"] == f"Intro\n\n![shot1.png](/api/v1/files/{stored['file_id']}/content)"
    assert read["revision"] == 2
    assert {(f["filename"], f["inline"]) for f in read["files"]} == {("shot[1].png", True), ("notes.txt", False)}

    download = await call("get_knowledge_file_link", file_id=stored["file_id"])
    url = urlsplit(download["url"])
    reply = await client.get(f"{url.path}?{url.query}")
    assert reply.status_code == 200 and reply.content == PNG
    await call("get_knowledge_file_link", who=bob, file_id=stored["file_id"], error="not_found")
    await call("create_knowledge_upload_link", who=bob, **target, filename="a.png", **keys(), error="not_found")

    # Dropping the link deletes the file, so it must be asked for.
    refused = await call("update_knowledge_section", **target, base_revision=2, content="Intro", **keys(),
                         error="invalid_request")
    assert refused["reason"] == "edit_would_delete_files_set_remove_files"
    await call("update_knowledge_section", **target, base_revision=2, content="Intro", remove_files=True, **keys())
    assert [f["filename"] for f in (await call("get_knowledge_section", **target))["files"]] == ["notes.txt"]


async def test_bad_files_tokens_and_permissions(call, keys, client, isolated_uploads, actor):
    _, _, section = await build(call, keys)
    link = await call("create_knowledge_upload_link", section_id=section, filename="page.html", **keys())
    await send(client, link, b"<html></html>", 400)
    await send(client, {"authorization": "Bearer wrong"}, PNG, 401)
    assert (await client.put("/api/v1/knowledge-notes/upload", content=PNG)).status_code == 401
    assert (await call("get_knowledge_section", section_id=section))["files"] == []

    reader = Principal(actor.grant, frozenset({"knowledge:read"}))
    await call("create_knowledge_upload_link", who=reader, section_id=section, filename="a.png", **keys(),
               error="forbidden")
    await call("create_knowledge_subject", who=reader, title="No", **keys(), error="forbidden")
    stranger = Principal(actor.grant, frozenset({"notes:read"}))
    await call("get_knowledge_section", who=stranger, section_id=section, error="forbidden")
