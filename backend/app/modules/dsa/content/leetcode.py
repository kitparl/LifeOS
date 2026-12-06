"""LeetCode links from the bundled catalog, including for already-seeded problems."""

from functools import cache

from app.modules.dsa.content.build import load_catalog
from app.modules.dsa.schemas import LeetCodeLink


@cache
def _links() -> dict[str, LeetCodeLink]:
    return {
        entry["slug"]: LeetCodeLink(
            url=f"https://leetcode.com/problems/{leetcode_slug}/",
            related=entry.get("leetcode_related", False),
        )
        for entry in load_catalog()["problems"]
        if (leetcode_slug := entry.get("leetcode_slug"))
    }


def leetcode_link(slug: str) -> LeetCodeLink | None:
    return _links().get(slug)
