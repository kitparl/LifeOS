
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, get_or_404
from app.core.record_filter import RecordFilter
from app.core.taxonomy import merge_names
from app.modules.wishlist.models import SUGGESTED_WISHLIST_CATEGORIES
from app.modules.wishlist.repository import WishlistRepository
from app.modules.wishlist.schemas import WishlistCreate, WishlistListItem, WishlistResponse, WishlistUpdate


class WishlistService:
    def __init__(self, db: AsyncSession):
        self.repo = WishlistRepository(db)

    async def list_items(
        self,
        user_id: str,
        category: str | None = None,
        status: str | None = None,
        limit: int = 25,
        offset: int = 0,
        target_year: int | None = None,
        priority: str | None = None,
        records: RecordFilter = RecordFilter(),
    ) -> tuple[list[WishlistListItem], int]:
        items, total = await self.repo.list_items(
            user_id,
            category=category,
            status=status,
            limit=limit,
            offset=offset,
            target_year=target_year,
            priority=priority,
            records=records,
        )
        return [WishlistListItem.model_validate(i) for i in items], total

    async def list_categories(self, user_id: str) -> list[str]:
        """Suggested defaults + user-created, de-duplicated (CI) and sorted."""
        stored = await self.repo.list_category_names(user_id)
        return merge_names(SUGGESTED_WISHLIST_CATEGORIES, stored)

    async def create_category(self, user_id: str, name: str) -> str:
        clean = name.strip()
        if not clean:
            raise BadRequestError("Category name required")
        await self.repo.ensure_category(user_id, clean)
        return clean

    async def get_item(self, user_id: str, item_id: str) -> WishlistResponse:
        item = get_or_404(await self.repo.get_by_id(user_id, item_id), "Wishlist item not found")
        return WishlistResponse.model_validate(item)

    async def title_candidates(self, user_id: str, title: str) -> list[str]:
        return await self.repo.title_candidates(user_id, title)

    async def create_item(self, user_id: str, data: WishlistCreate) -> WishlistResponse:
        item = await self.repo.create(user_id, data)
        return WishlistResponse.model_validate(item)

    async def update_item(self, user_id: str, item_id: str, data: WishlistUpdate) -> WishlistResponse:
        item = get_or_404(await self.repo.get_by_id(user_id, item_id), "Wishlist item not found")
        updated = await self.repo.update(item, data)
        return WishlistResponse.model_validate(updated)

    async def delete_item(self, user_id: str, item_id: str) -> None:
        item = get_or_404(await self.repo.get_by_id(user_id, item_id), "Wishlist item not found")
        await self.repo.delete(item)
