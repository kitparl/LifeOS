"""Live news through the user's own FreeNewsAPI quota, and their saved articles. Read only."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.pagination import Pagination
from app.core.record_filter import DateSort
from app.core.text import is_http_url
from app.modules.news.categories import CATEGORIES
from app.modules.news.rate_limit import proxy_limit_key
from app.modules.news.schemas import COUNTRY_PATTERN, LANG_PATTERN, URL_MAX, NewsDatePreset, NewsSort
from app.modules.news.service import ArticleQuery, NewsService

from ..errors import Refused
from ..registry import Context, Input, Page, Registry
from .common import SearchText
from .productivity import Results

Category = Literal[tuple(c.id for c in CATEGORIES)]


class NewsQuery(Page):
    query: str | None = Field(None, min_length=1, max_length=200, description="Search words. Not with category.")
    category: Category | None = None
    country: str | None = Field(None, pattern=COUNTRY_PATTERN, description="Two capitals, such as IN.")
    lang: str | None = Field(None, pattern=LANG_PATTERN, description="Such as en or hi.")
    date: NewsDatePreset | None = None
    sort: NewsSort = "date"


class Article(BaseModel):
    title: str
    url: str
    description: str | None
    published_at: datetime | None
    host: str | None


class Headlines(BaseModel):
    items: list[Article]
    has_more: bool
    fetched_at: datetime | None


class ArticleUrl(Input):
    url: str = Field(min_length=1, max_length=URL_MAX)


class ArticleDetail(Article):
    author: str | None
    excerpt: list[str]


class SavedNewsFilter(Page):
    query: SearchText | None = None
    sort: DateSort = Field("newest", description="By the time it was saved.")


class SavedArticle(BaseModel):
    id: str
    title: str
    article_url: str
    description: str | None
    publisher: str | None
    published_at: datetime | None
    saved_at: datetime


async def get_news(ctx: Context, args: NewsQuery) -> Headlines:
    """Read current headlines by topic, category or country. Name the source and link of each story."""
    if args.query and args.category:
        raise Refused("use_query_or_category", "query", "category")
    query = ArticleQuery(q=args.query, **args.model_dump(exclude={"query"}))
    page = await NewsService(ctx.db).articles(ctx.user_id, query, proxy_key=proxy_limit_key(ctx.user_id, None))
    items = [Article.model_validate(item, from_attributes=True) for item in page.items]
    return Headlines(items=items, has_more=page.has_more, fetched_at=page.fetched_at)


async def get_news_article(ctx: Context, args: ArticleUrl) -> ArticleDetail:
    """Read the opening paragraphs of one article, using a URL returned by get_news or list_saved_news."""
    if not is_http_url(args.url):
        raise Refused("url_must_be_http", "url")
    service = NewsService(ctx.db)
    article = await service.article_detail(ctx.user_id, args.url, proxy_key=proxy_limit_key(ctx.user_id, None))
    return ArticleDetail.model_validate(article, from_attributes=True)


async def list_saved_news(ctx: Context, args: SavedNewsFilter) -> Results[SavedArticle]:
    """List or search articles the user saved in LifeOS, latest first by default."""
    page = await NewsService(ctx.db).list_saved(
        ctx.user_id,
        "all",
        Pagination(limit=args.limit, offset=args.offset),
        query=args.query,
        sort=args.sort,
        purge=False,
    )
    items = [SavedArticle.model_validate(item, from_attributes=True) for item in page.items]
    return Results[SavedArticle](items=items, total=page.total)


def register(registry: Registry) -> None:
    registry.register(get_news, "news", "read", "news:read", external=True)
    registry.register(get_news_article, "news", "read", "news:read", external=True)
    registry.register(list_saved_news, "news", "read", "news:read")
