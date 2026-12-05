from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.wishlist.schemas import (
    WishlistCategoryCreate,
    WishlistCreate,
    WishlistListItem,
    WishlistResponse,
    WishlistUpdate,
)
from app.modules.wishlist.service import WishlistService

router = APIRouter(prefix="/wishlist", tags=["wishlist"])


@router.get("/categories", response_model=list[str])
async def list_wishlist_categories(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await WishlistService(db).list_categories(user.id)


@router.post("/categories", response_model=list[str], status_code=status.HTTP_201_CREATED)
async def create_wishlist_category(
    data: WishlistCategoryCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await WishlistService(db).create_category(user.id, data.name)
    return await WishlistService(db).list_categories(user.id)


@router.get("/items", response_model=list[WishlistListItem])
async def list_wishlist_items(
    response: Response,
    category: str | None = Query(default=None),
    status: str | None = Query(
        default=None,
        pattern="^(incomplete|in_progress|completed|delayed)$",
    ),
    target_year: int | None = Query(default=None, ge=1900, le=9999),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, total = await WishlistService(db).list_items(
        user.id, category=category, status=status, limit=limit, offset=offset, target_year=target_year
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.post("/items", response_model=WishlistResponse, status_code=status.HTTP_201_CREATED)
async def create_wishlist_item(
    data: WishlistCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await WishlistService(db).create_item(user.id, data)


@router.get("/items/{item_id}", response_model=WishlistResponse)
async def get_wishlist_item(
    item_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await WishlistService(db).get_item(user.id, item_id)


@router.patch("/items/{item_id}", response_model=WishlistResponse)
async def update_wishlist_item(
    item_id: str,
    data: WishlistUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await WishlistService(db).update_item(user.id, item_id, data)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_wishlist_item(
    item_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await WishlistService(db).delete_item(user.id, item_id)
